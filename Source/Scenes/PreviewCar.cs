using System;
using Microsoft.Xna.Framework;

namespace MonoRC.Scenes;

internal enum TrackSurfaceKind { Asphalt, Dirt, Grass }

internal readonly record struct TrackSurfaceSample(
    TrackSurfaceKind Kind, float Height, Vector3 Normal, float Grip)
{
    public static readonly TrackSurfaceSample Fallback =
        new(TrackSurfaceKind.Grass, 0, Vector3.Up, 0.42f);
}


// Route playback and stock-equivalent Onroad/Drift manual controls.
internal sealed class PreviewCar
{
    private readonly Func<float, Vector3> _sample;
    private readonly float _length, _laneOffset, _wheelbase, _noLoadSpeedMps;
    private readonly VehicleDriveProfile _onroad, _drift;
    private readonly Func<Vector3, TrackSurfaceSample> _surfaceAt;
    private readonly float _gravityMps2;
    private readonly Func<Vector3, Vector3, Vector3, (bool Hit, Vector3 Position, Vector3 Normal)> _move;
    // Collision state: lateral push velocity from car-car/track impacts
    // and, while automatic, a decaying offset from the route pose so a
    // pushed car deviates and then rejoins its racing line smoothly.
    private Vector3 _collisionVelocity;
    private Vector3 _collisionOffset;
    private VehicleDriveProfile _profile;
    private float _travel, _speed, _rearSlipAngle, _rearSlipVelocity;
    private float _rearSlipRate, _courseRate;
    // Drift gyro state: player steering is kept apart from the gyro
    // counter-steer correction; Steering (visual/effective) is their sum.
    private float _playerSteering, _gyroCorrection, _yawRate;
    private float _raceDistance;
    private readonly float _lanePhase;
    private float _acceleration, _brake, _reverse, _steerInput;
    private bool _manual;
    // Smooth rejoin of the automatic route after manual control ends:
    // blend from the manual pose to the route pose instead of snapping.
    private float _rejoinBlend = 1f;
    private Vector3 _rejoinFromPosition;
    private float _rejoinFromYaw;

    public Vector3 Position { get; private set; }
    public Vector3 Forward { get; private set; }
    public float Yaw { get; private set; }
    public float Steering { get; private set; }
    public float Distance { get; private set; }
    public bool IsManual => _manual;
    // Cumulative route distance, used to rank the automatic race.
    public float RaceDistance => _raceDistance;
    public float Travel => _travel;
    public string ProfileName => _profile.Name;
    public string SurfaceName => _surfaceAt(Position).Kind switch
    {
        TrackSurfaceKind.Asphalt => "asfalto",
        TrackSurfaceKind.Dirt => "terra",
        _ => "grama"
    };
    public float SpeedKph => _speed * 3.6f;
    public bool IsReversing => _speed < -0.01f;
    public float RearSlipDegrees => MathHelper.ToDegrees(_rearSlipAngle);
    // Course (velocity direction) is heading + rear slip angle. In a
    // held drift the nose points INTO the turn, offset from the course
    // by the drift angle, while BOTH angles keep rotating together.
    public float CourseYaw => Yaw + _rearSlipAngle;
    public Vector3 TravelDirection =>
        new(MathF.Sin(CourseYaw), 0, MathF.Cos(CourseYaw));
    public float DriftAngleDegrees => -RearSlipDegrees;
    public float CourseRateDegreesPerSecond => MathHelper.ToDegrees(_courseRate);
    public float GyroCorrectionDegrees => MathHelper.ToDegrees(_gyroCorrection);
    public float SpeedMps => _speed;
    // Speed-sensitive steering lock actually available right now.
    public float EffectiveMaxSteeringDegrees =>
        MathHelper.ToDegrees(EffectiveMaxSteeringRadians);
    // Instantaneous trajectory radius (course arc), metres.
    public float TurnRadiusM => MathF.Abs(_courseRate) > 0.001f
        ? MathF.Abs(_speed) / MathF.Abs(_courseRate)
        : float.PositiveInfinity;

    // Effective steering lock decays with speed:
    //   lock(v) = maxSteer / (1 + sensitivity * (v / vRef)^2)
    // so full input at speed describes a wide, progressive arc
    // (radius = wheelbase / tan(lock)) instead of snapping sideways,
    // while low-speed manoeuvring keeps nearly the full lock.
    private float EffectiveMaxSteeringRadians
    {
        get
        {
            float ratio = MathF.Abs(_speed)
                / MathF.Max(_profile.SteeringSpeedReferenceMps, 0.05f);
            return _profile.MaxSteeringRadians
                / (1f + _profile.SteeringSpeedSensitivity * ratio * ratio);
        }
    }
    public float PlayerSteeringDegrees => MathHelper.ToDegrees(_playerSteering);
    public float YawRateDegreesPerSecond => MathHelper.ToDegrees(_yawRate);
    public bool GyroActive => _profile.Gyro.Enabled && _profile.Gyro.Gain > 0;
    public Vector3 Velocity => TravelDirection * _speed + _collisionVelocity;
    public float MaximumSpeedKph => _noLoadSpeedMps * _profile.MaxSpeedFactor * 3.6f;

    public PreviewCar(Func<float, Vector3> sample, float length, float initialTravel,
        float laneOffset, float wheelbase, float noLoadSpeedMps,
        VehicleDriveProfile onroad, VehicleDriveProfile drift, VehicleDriveProfile defaultProfile,
        Func<Vector3, TrackSurfaceSample> surfaceAt, float gravityMps2,
        Func<Vector3, Vector3, Vector3, (bool Hit, Vector3 Position, Vector3 Normal)> move)
    {
        _sample = sample;
        _length = length;
        _laneOffset = laneOffset;
        _lanePhase = laneOffset >= 0 ? 0f : MathF.PI;
        _wheelbase = wheelbase;
        _noLoadSpeedMps = noLoadSpeedMps;
        _onroad = onroad;
        _drift = drift;
        _profile = defaultProfile;
        _surfaceAt = surfaceAt;
        _gravityMps2 = gravityMps2;
        _move = move;
        Reset(initialTravel);
    }

    public void Reset(float travel)
    {
        _travel = travel;
        _raceDistance = 0;
        _speed = _rearSlipAngle = _rearSlipVelocity = _rearSlipRate = _courseRate = 0;
        _acceleration = _brake = _reverse = _steerInput = 0;
        Steering = Distance = 0;
        _playerSteering = _gyroCorrection = _yawRate = 0;
        _manual = false;
        _collisionVelocity = _collisionOffset = Vector3.Zero;
        SetRoutePose();
    }

    public void SelectProfile(bool drift) => _profile = drift ? _drift : _onroad;

    public void SetInput(float acceleration, float brake, float reverse, float steering)
    {
        _acceleration = Math.Clamp(acceleration, 0, 1);
        _brake = Math.Clamp(brake, 0, 1);
        _reverse = Math.Clamp(reverse, 0, 1);
        _steerInput = Math.Clamp(steering, -1, 1);
        if (!_manual && (_acceleration > 0 || _brake > 0 || _reverse > 0 || _steerInput != 0))
            TakeControl();
    }

    // Deterministic drift-capture placement (env-gated): open area,
    // known heading, manual control, no residual slip/collision state.
    public void PlaceForCapture(Vector3 position, float yaw)
    {
        Position = SampleGround(position);
        Yaw = yaw;
        Forward = new Vector3(MathF.Sin(Yaw), 0, MathF.Cos(Yaw));
        _speed = _rearSlipAngle = _rearSlipVelocity = _rearSlipRate = _courseRate = 0;
        _playerSteering = _gyroCorrection = _yawRate = 0;
        Steering = 0;
        _collisionVelocity = _collisionOffset = Vector3.Zero;
        _manual = true;
    }

    public void TakeControl(bool keepSpeed = false)
    {
        if (!keepSpeed)
            _speed = 0;
        // Position already includes any collision offset; from here the
        // player owns the pose directly.
        _collisionOffset = Vector3.Zero;
        _manual = true;
    }

    // External collision resolution (car-car push or track wall): move
    // the car out of penetration and apply the impact impulse. While
    // automatic the displacement goes into the decaying route offset;
    // while manual it moves the pose directly.
    public void ApplyCollision(Vector3 displacement, Vector3 impulse)
    {
        displacement.Y = 0;
        impulse.Y = 0;
        if (_manual)
            Position = SampleGround(Position + displacement);
        else
            _collisionOffset += displacement;
        _speed += Vector3.Dot(impulse, TravelDirection);
        _collisionVelocity += impulse - TravelDirection * Vector3.Dot(impulse, TravelDirection);
    }

    // Track wall: cancel the velocity component into the wall so the
    // car slides along it instead of stopping dead.
    public void ApplyTrackCorrection(Vector3 displacement, Vector3 normal)
    {
        float into = Vector3.Dot(Velocity, normal);
        ApplyCollision(displacement, into < 0 ? -normal * into : Vector3.Zero);
    }

    // Hand the car back to the automatic race: it rejoins the route at
    // the nearest point (travel supplied by the scene) and keeps racing
    // on its own while the player drives the other car. The pose blends
    // from wherever manual control left it to the route pose, so there
    // is no visible teleport.
    public void ResumeAutomatic(float nearestTravel)
    {
        _acceleration = _brake = _reverse = _steerInput = 0;
        _rejoinFromPosition = Position;
        _rejoinFromYaw = Yaw;
        _rejoinBlend = 0f;
        _travel = ((nearestTravel % _length) + _length) % _length;
        _speed = MathF.Max(MathF.Abs(_speed), 0.25f);
        _rearSlipAngle = _rearSlipVelocity = _rearSlipRate = _courseRate = 0;
        _manual = false;
    }

    private static float MoveTowards(float value, float target, float amount) =>
        value + Math.Clamp(target - value, -amount, amount);

    private static float AngleDifference(float target, float current) =>
        MathF.Atan2(MathF.Sin(target - current), MathF.Cos(target - current));

    private Vector3 RoutePosition(float travel, out Vector3 forward)
    {
        forward = Vector3.Normalize(_sample(travel + 0.12f) - _sample(travel - 0.12f));
        var right = Vector3.Normalize(Vector3.Cross(Vector3.Up, forward));
        float racingLine = _laneOffset + MathF.Sin(travel * 0.11f + _lanePhase) * 0.055f;
        return _sample(travel) + right * racingLine;
    }

    private void SetRoutePose()
    {
        Position = RoutePosition(_travel, out var forward);
        Position = SampleGround(Position);
        Forward = forward;
        Yaw = MathF.Atan2(forward.X, forward.Z);
    }

    private Vector3 SampleGround(Vector3 position)
    {
        var surface = _surfaceAt(position);
        position.Y = surface.Height;
        return position;
    }


    // Rear slip (beta = course - heading) oscillator. Drift tires set
    // how far/fast the rear axle breaks away: lower rear grip -> larger
    // slip angle, less damping. The gyro adds damping and trims the
    // target angle, so the slip settles into a held drift angle instead
    // of oscillating into a spin. Returns d(beta)/dt so the caller can
    // rotate the HEADING with the course (headingRate = courseRate -
    // betaRate): while beta builds, the nose rotates into the turn
    // faster than the velocity direction; once beta is held, heading
    // and course rotate together and the car truly drifts around the
    // corner instead of sliding diagonally with a straight nose.
    private float UpdateRearSlip(float steerRatio, float slipSpeed, float elapsed)
    {
        if (_profile.RearSlipMaxAngleRadians <= 0 || elapsed <= 0)
        {
            _rearSlipAngle = _rearSlipVelocity = _rearSlipRate = 0;
            return 0;
        }
        float rearGrip = _profile.Tires.RearGripCoefficient;
        float slipScale = Math.Clamp((1f - rearGrip) / 0.64f, 0.55f, 1.25f);
        float effectiveMax = _profile.RearSlipMaxAngleRadians;
        if (GyroActive)
            effectiveMax *= 1f - 0.12f * _profile.Gyro.Gain * _profile.Gyro.HeadingHold;
        float targetRearSlip = -steerRatio * _profile.RearSlipMaxAngleRadians
            * slipSpeed * slipScale;
        targetRearSlip = Math.Clamp(targetRearSlip, -effectiveMax, effectiveMax);
        float frequency = MathHelper.TwoPi * _profile.RearSlipOscillationHz;
        float dampingRatio = _profile.RearSlipDampingRatio
            * (0.55f + 0.45f * rearGrip);
        if (GyroActive)
            dampingRatio += _profile.Gyro.Gain * _profile.Gyro.HeadingHold * 0.55f;
        float restoring = (targetRearSlip - _rearSlipAngle) * frequency * frequency;
        float damping = 2 * dampingRatio * frequency * _rearSlipVelocity;
        _rearSlipVelocity += (restoring - damping) * elapsed;
        // The rear axle breaks away progressively, not instantly; the
        // gyro keeps that breakaway (and the recovery) more measured.
        // On a direction change (target slip opposite the current
        // beta, e.g. flicking drift left->right) the transition cap
        // is multiplied so beta swaps sign promptly instead of
        // holding the old drift angle against the new input.
        float maxSlipRate = GyroActive ? 1.05f : 1.7f;
        if (targetRearSlip * _rearSlipAngle < 0)
            maxSlipRate *= _profile.RearSlipReversalRateMultiplier;
        _rearSlipVelocity = Math.Clamp(_rearSlipVelocity, -maxSlipRate, maxSlipRate);
        float previousSlip = _rearSlipAngle;
        float nextSlip = Math.Clamp(_rearSlipAngle + _rearSlipVelocity * elapsed,
            -_profile.RearSlipMaxAngleRadians, _profile.RearSlipMaxAngleRadians);
        if (MathF.Abs(nextSlip) >= _profile.RearSlipMaxAngleRadians)
            _rearSlipVelocity *= 0.4f;
        _rearSlipAngle = nextSlip;
        _rearSlipRate = (_rearSlipAngle - previousSlip) / elapsed;
        return _rearSlipRate;
    }

    // Drift gyro: counter-steer opposite the rear slip so the front
    // wheels point along the travel direction / into the slide while
    // the body stays angled into the turn. It stabilises the drift
    // angle (see UpdateRearSlip); it must NOT cancel the heading
    // rotation, or the car just slides diagonally with a straight nose.
    private void UpdateGyro(float elapsed)
    {
        var gyro = _profile.Gyro;
        float target = 0;
        if (gyro.Enabled && gyro.Gain > 0 && MathF.Abs(_speed) > 0.05f)
        {
            target = gyro.Gain * (_rearSlipAngle * gyro.HeadingHold * 1.9f
                - _yawRate * gyro.YawRateDamping * 0.10f);
            target = Math.Clamp(target,
                -gyro.MaxCorrectionRadians, gyro.MaxCorrectionRadians);
        }
        _gyroCorrection = MoveTowards(_gyroCorrection, target,
            elapsed * gyro.CorrectionRateRadiansPerSecond);
    }

    private void UpdateManual(float elapsed)
    {
        // Servo dynamics: the wheel angle chases the (speed-sensitive)
        // target at the profile steering rate -- pressing or releasing
        // the key never jumps the angle, and at speed the available
        // lock itself shrinks, so the car arcs instead of sidestepping.
        // Reversal exception: while the wheels are still on the
        // opposite side of centre from the new target (right->left
        // flick), the servo crosses at the faster reversal rate, like
        // a real RC servo sweeping through centre; once past centre
        // the normal progressive rate builds the new lock.
        float effectiveLock = EffectiveMaxSteeringRadians;
        float shapedInput = MathF.Sign(_steerInput)
            * MathF.Pow(MathF.Abs(_steerInput),
                _profile.SteeringInputExponent);
        float steeringTarget = shapedInput * effectiveLock;
        float steeringRate = _steerInput == 0
            ? _profile.SteeringReturnRadiansPerSecond
            : _playerSteering * steeringTarget < 0
                ? _profile.SteeringReversalRateRadiansPerSecond
                : _profile.SteeringRateRadiansPerSecond;
        _playerSteering = MoveTowards(_playerSteering,
            steeringTarget, elapsed * steeringRate);

        float maxForward = _noLoadSpeedMps * _profile.MaxSpeedFactor;
        float maxReverse = _noLoadSpeedMps * _profile.ReverseSpeedFactor;
        var surface = _surfaceAt(Position);
        float traction = surface.Grip;
        float slopeAcceleration = surface.Normal.Y > 0.05f
            ? _gravityMps2 * (surface.Normal.X * Forward.X + surface.Normal.Z * Forward.Z) / surface.Normal.Y
            : 0;
        // S/Down/X are one brake/reverse control, like an RC ESC trigger
        // pushed forward: while moving forward it brakes to a stop, then
        // reverse engages (negative speed, capped by ReverseSpeedFactor).
        // W/Up mirrors it: while reversing it brakes to a stop first,
        // then accelerates forward.
        float brakeReverse = MathF.Max(_brake, _reverse);
        if (brakeReverse > 0)
        {
            if (_speed > 0)
                _speed = MoveTowards(_speed, 0, (_profile.BrakingMps2 * traction + MathF.Max(0, -slopeAcceleration)) * brakeReverse * elapsed);
            else
                _speed = MoveTowards(_speed, -maxReverse * (0.62f + 0.38f * traction),
                    _profile.AccelerationMps2 * traction * brakeReverse * elapsed);
        }
        else if (_acceleration > 0)
        {
            if (_speed < 0)
                _speed = MoveTowards(_speed, 0, _profile.BrakingMps2 * traction * _acceleration * elapsed);
            else
            {
                float targetSpeed = maxForward * (0.62f + 0.38f * traction);
                _speed = MoveTowards(_speed, targetSpeed,
                    _profile.AccelerationMps2 * traction * _acceleration * elapsed);
            }
        }
        else
        {
            float rollingResistance = _profile.CoastDecelerationMps2 * (1.65f - 0.65f * traction);
            _speed = MoveTowards(_speed, 0, rollingResistance * elapsed);
        }
        _speed += slopeAcceleration * elapsed;
        _speed = Math.Clamp(_speed, -maxReverse * 1.1f, maxForward * 1.1f);

        float step = _speed * elapsed;
        float steerRatio = effectiveLock > 0
            ? Math.Clamp(_playerSteering / effectiveLock, -1, 1) : 0;
        float slipSpeed = Math.Clamp((MathF.Abs(_speed)
                - _profile.RearSlipSpeedThresholdMps)
            / Math.Max(maxForward - _profile.RearSlipSpeedThresholdMps, 0.01f), 0, 1);
        float betaRate = UpdateRearSlip(steerRatio, slipSpeed, elapsed);
        UpdateGyro(elapsed);
        // Effective front-wheel angle = driver + gyro counter-steer.
        // In a held drift this ends up opposite the turn direction:
        // the wheels point where the car is actually travelling while
        // the nose stays angled into the corner.
        Steering = Math.Clamp(_playerSteering + _gyroCorrection,
            -(_profile.MaxSteeringRadians + _profile.Gyro.MaxCorrectionRadians),
            _profile.MaxSteeringRadians + _profile.Gyro.MaxCorrectionRadians);
        float frontGrip = _profile.Tires.FrontGripCoefficient;
        // Course (velocity-direction) turn rate from the steering
        // geometry, capped by the lateral force the tires can still
        // generate while sliding. Drift tires lower that cap, so the
        // trajectory curves in a wide, held arc instead of gripping
        // around a tight radius -- but it always keeps curving.
        // Bicycle model: courseRate = v / wheelbase * tan(steer).
        // Radius = wheelbase / tan(steer) is therefore set by the
        // speed-sensitive lock above, and the lateral acceleration
        // aLat = v * courseRate is capped by tire grip, so at speed
        // the arc opens up instead of the heading snapping around.
        // Stopped (v ~ 0) the rate is ~0: wheels may steer, car does
        // not rotate. The rate itself is jerk-limited (response), so
        // lateral movement builds progressively along the arc.
        float rawCourseRate = _speed / _wheelbase * MathF.Tan(_playerSteering)
            * (1 + _profile.YawAssist) * (0.45f + 0.55f * frontGrip);
        float availableLateral = MathF.Max(0.1f, _profile.LateralGripMps2
            * traction * (frontGrip + _profile.Tires.RearGripCoefficient) / 2f);
        float maxCourseRate = availableLateral
            / MathF.Max(MathF.Abs(_speed), 0.35f);
        float targetCourseRate = Math.Clamp(rawCourseRate,
            -maxCourseRate, maxCourseRate);
        // Asymmetric jerk: building a turn from straight (or
        // deepening it) uses the progressive response, but killing
        // the current turn rate when the target has the opposite
        // sign uses the faster reversal response -- otherwise the
        // car keeps curving the old way for over a second after a
        // direction change. Past zero, the normal response builds
        // the new arc progressively again.
        float courseResponse = targetCourseRate * _courseRate < 0
            ? _profile.CourseRateReversalResponseRadiansPerSecond2
            : _profile.CourseRateResponseRadiansPerSecond2;
        _courseRate = MoveTowards(_courseRate, targetCourseRate,
            courseResponse * elapsed);
        // Heading follows the course, offset by the drift angle:
        // headingRate = courseRate - betaRate. Building beta rotates
        // the nose into the turn ahead of the velocity; holding beta
        // rotates nose and velocity together around the corner;
        // recovering beta (steering released / counter-steered by the
        // driver) rotates the nose back in line with the velocity.
        float headingRate = _courseRate - betaRate;
        _yawRate = headingRate;
        Yaw += headingRate * elapsed;
        Forward = new Vector3(MathF.Sin(Yaw), 0, MathF.Cos(Yaw));

        float travelYaw = Yaw + _rearSlipAngle;
        var travelDirection = new Vector3(MathF.Sin(travelYaw), 0, MathF.Cos(travelYaw));
        var previous = Position;
        var proposed = Position + travelDirection * step
            + _collisionVelocity * elapsed;
        _collisionVelocity *= MathF.Exp(-3f * elapsed);
        var result = _move(previous, proposed, Forward);
        Position = result.Position;
        Distance += Vector3.Distance(previous, Position) * MathF.Sign(step);
        if (result.Hit)
        {
            // Slide along the barrier: cancel only the into-wall
            // velocity component, keep the tangential part (and the
            // reverse/steering controls) working.
            float into = Vector3.Dot(Velocity, result.Normal);
            if (into < 0)
            {
                var impulse = -result.Normal * into;
                _speed += Vector3.Dot(impulse, TravelDirection);
                _collisionVelocity += impulse
                    - TravelDirection * Vector3.Dot(impulse, TravelDirection);
            }
            _rearSlipVelocity = 0;
        }
        Position = SampleGround(Position);
    }

    public void Update(float elapsed)
    {
        if (_manual)
        {
            UpdateManual(elapsed);
            return;
        }

        var surface = _surfaceAt(Position);
        float routeSpeedTarget = _noLoadSpeedMps * _profile.MaxSpeedFactor * (0.62f + 0.38f * surface.Grip);
        // Same speed/curvature law as manual: v <= sqrt(aLat / kappa)
        // for the route curvature ahead, so automatic cars slow for
        // tight bends and arc through them instead of zig-zagging.
        {
            var ahead0 = Vector3.Normalize(_sample(_travel + 0.6f) - _sample(_travel + 0.36f));
            var ahead1 = Vector3.Normalize(_sample(_travel + 0.84f) - _sample(_travel + 0.6f));
            float kappa = MathF.Abs(AngleDifference(
                MathF.Atan2(ahead1.X, ahead1.Z),
                MathF.Atan2(ahead0.X, ahead0.Z))) / 0.24f;
            if (kappa > 0.01f)
            {
                float aLat = MathF.Max(0.5f, _profile.LateralGripMps2
                    * surface.Grip
                    * (_profile.Tires.FrontGripCoefficient
                        + _profile.Tires.RearGripCoefficient) / 2f);
                routeSpeedTarget = MathF.Min(routeSpeedTarget,
                    MathF.Sqrt(aLat / kappa));
            }
        }
        float slopeAcceleration = surface.Normal.Y > 0.05f
            ? _gravityMps2 * (surface.Normal.X * Forward.X + surface.Normal.Z * Forward.Z) / surface.Normal.Y
            : 0;
        _speed = MoveTowards(_speed, routeSpeedTarget, _profile.AccelerationMps2 * surface.Grip * elapsed);
        _speed += slopeAcceleration * elapsed;
        _speed = MathF.Max(0.25f, _speed);
        float routeStep = elapsed * _speed;
        _travel = (_travel + routeStep) % _length;
        _raceDistance += routeStep;
        Distance += routeStep;
        SetRoutePose();
        if (_rejoinBlend < 1f)
        {
            _rejoinBlend = MathF.Min(1f, _rejoinBlend + elapsed / 1.5f);
            float t = _rejoinBlend * _rejoinBlend * (3f - 2f * _rejoinBlend);
            Position = Vector3.Lerp(_rejoinFromPosition, Position, t);
            Yaw = _rejoinFromYaw + AngleDifference(Yaw, _rejoinFromYaw) * t;
            Forward = new Vector3(MathF.Sin(Yaw), 0, MathF.Cos(Yaw));
            Position = SampleGround(Position);
        }
        // Collision offset: pushed cars deviate from the racing line
        // and ease back instead of snapping to the route pose.
        _collisionOffset += _collisionVelocity * elapsed;
        _collisionVelocity *= MathF.Exp(-3f * elapsed);
        _collisionOffset *= MathF.Exp(-0.6f * elapsed);
        if (_collisionOffset.LengthSquared() > 1e-8f)
            Position = SampleGround(Position + _collisionOffset);
        var before = Vector3.Normalize(_sample(_travel) - _sample(_travel - 0.24f));
        var after = Vector3.Normalize(_sample(_travel + 0.24f) - _sample(_travel));
        float delta = AngleDifference(MathF.Atan2(after.X, after.Z), MathF.Atan2(before.X, before.Z));
        float target = Math.Clamp(MathF.Atan(_wheelbase * delta / 0.24f),
            -EffectiveMaxSteeringRadians, EffectiveMaxSteeringRadians);
        float autoSteeringRate = _playerSteering * target < 0
            ? _profile.SteeringReversalRateRadiansPerSecond
            : _profile.SteeringRateRadiansPerSecond;
        _playerSteering = MoveTowards(_playerSteering, target,
            elapsed * autoSteeringRate);
        // Automatic cars drift with the same gyro/tire model: rear slip
        // from route curvature, gyro counter-steers the front wheels,
        // nose points into the turn while travel follows the route.
        float autoLock = EffectiveMaxSteeringRadians;
        float autoSteerRatio = autoLock > 0
            ? Math.Clamp(_playerSteering / autoLock, -1, 1) : 0;
        float autoSlipSpeed = Math.Clamp(MathF.Abs(_speed)
            / Math.Max(_noLoadSpeedMps * _profile.MaxSpeedFactor, 0.01f), 0, 1);
        UpdateRearSlip(autoSteerRatio, autoSlipSpeed, elapsed);
        _yawRate = _speed * delta / 0.24f;
        _courseRate = _yawRate;
        UpdateGyro(elapsed);
        Steering = Math.Clamp(_playerSteering + _gyroCorrection,
            -(_profile.MaxSteeringRadians + _profile.Gyro.MaxCorrectionRadians),
            _profile.MaxSteeringRadians + _profile.Gyro.MaxCorrectionRadians);
        if (MathF.Abs(_rearSlipAngle) > 0.0001f && _rejoinBlend >= 1f)
        {
            Yaw -= _rearSlipAngle;
            Forward = new Vector3(MathF.Sin(Yaw), 0, MathF.Cos(Yaw));
        }
    }
}
