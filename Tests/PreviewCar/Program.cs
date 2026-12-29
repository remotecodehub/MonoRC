using System;
using System.Globalization;
using System.IO;
using MonoRC.Localization;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Input;
using MonoRC;
using MonoRC.Scenes;

const float length = 100;
float radius = length / MathHelper.TwoPi;
Vector3 Sample(float distance)
{
    float angle = distance / radius;
    return new Vector3(radius * MathF.Cos(angle), 0, radius * MathF.Sin(angle));
}
TrackSurfaceSample Surface(Vector3 _) =>
    new(TrackSurfaceKind.Asphalt, 0, Vector3.Up, 1f);
(bool, Vector3, Vector3) Move(Vector3 from, Vector3 to, Vector3 forward) =>
    (false, to, Vector3.Up);

VehicleDriveProfile Profile(string name, GyroSettings gyro, TireSettings tires,
    float maxSteerDeg = 29) => new(
    name, 0.5f, 0.16f, 1.5f, 3.5f, 0.65f,
    MathHelper.ToRadians(maxSteerDeg), MathHelper.ToRadians(36),
    MathHelper.ToRadians(34), 6.2f, 0.12f, 1.5f,
    MathHelper.ToRadians(28), 1.7f, 0.48f, gyro, tires,
    SteeringSpeedReferenceMps: 1.5f, SteeringSpeedSensitivity: 0.38f,
    CourseRateResponseRadiansPerSecond2: MathHelper.ToRadians(60),
    SteeringReversalRateRadiansPerSecond: MathHelper.ToRadians(92),
    SteeringInputExponent: 1.15f,
    CourseRateReversalResponseRadiansPerSecond2: MathHelper.ToRadians(255),
    RearSlipReversalRateMultiplier: 2.2f);

var onroad = Profile("Onroad", GyroSettings.Disabled, TireSettings.Stock, 25)
    with { RearSlipMaxAngleRadians = 0, LateralGripMps2 = 5.2f,
        SteeringRateRadiansPerSecond = MathHelper.ToRadians(28),
        SteeringReturnRadiansPerSecond = MathHelper.ToRadians(36),
        SteeringSpeedReferenceMps = 1.4f, SteeringSpeedSensitivity = 0.38f,
        CourseRateResponseRadiansPerSecond2 = MathHelper.ToRadians(65),
        SteeringReversalRateRadiansPerSecond = MathHelper.ToRadians(72),
        CourseRateReversalResponseRadiansPerSecond2 = MathHelper.ToRadians(230),
        RearSlipReversalRateMultiplier = 1f };
var gyroOn = new GyroSettings(true, 0.9f, MathHelper.ToRadians(28),
    MathHelper.ToRadians(240), 0.65f, 0.55f);
var driftTires = new TireSettings(0.88f, 0.36f);
var driftGyro = Profile("Drift", gyroOn, driftTires);
var driftNoGyro = Profile("Drift", GyroSettings.Disabled, driftTires);

PreviewCar Create(VehicleDriveProfile drift) => new(Sample, length, 0, 0,
    0.26f, 7.83f, onroad, drift, drift, Surface, 9.81f, Move);
void Check(bool condition, string message)
{
    if (!condition) throw new Exception(message);
}

// Sustained full-lock drift entry: accelerate + steer for 4 s.
// The regression being pinned: heading (nose) must ROTATE WITH the
// course at a held drift angle -- nose into the turn, velocity
// deflected by the drift angle, trajectory curving -- instead of the
// old diagonal slide with a straight nose (heading ~fixed while the
// velocity direction sat offset by beta).
(PreviewCar Car, float MaxSlip, float YawTravel, float CourseTravel,
    float MinRadius, float MaxRadius) RunDrift(
    VehicleDriveProfile drift, bool samples = false)
{
    var car = Create(drift);
    float maxSlip = 0, yaw0 = car.Yaw, course0 = car.CourseYaw;
    float yawTravel = 0, courseTravel = 0, prevYaw = car.Yaw, prevCourse = car.CourseYaw;
    float minRadius = float.PositiveInfinity, maxRadius = 0;
    Vector3 prevPos = car.Position;
    for (int i = 0; i < 240; i++)
    {
        car.SetInput(1, 0, 0, 1);
        car.Update(1f / 60f);
        maxSlip = MathF.Max(maxSlip, MathF.Abs(car.RearSlipDegrees));
        yawTravel += MathHelper.ToDegrees(car.Yaw - prevYaw);
        courseTravel += MathHelper.ToDegrees(car.CourseYaw - prevCourse);
        prevYaw = car.Yaw; prevCourse = car.CourseYaw;
        if (i >= 180) // held-drift window: trajectory curvature radius
        {
            float stepLength = Vector3.Distance(prevPos, car.Position);
            float courseStep = MathF.Abs(car.CourseRateDegreesPerSecond) * MathF.PI / 180f / 60f;
            if (courseStep > 0.0001f)
            {
                float radius = stepLength / courseStep;
                minRadius = MathF.Min(minRadius, radius);
                maxRadius = MathF.Max(maxRadius, radius);
            }
        }
        prevPos = car.Position;
        if (samples && i % 15 == 0)
            Console.WriteLine(
                $"SAMPLE t={i / 60f:0.00} x={car.Position.X:0.000} z={car.Position.Z:0.000} " +
                $"yaw={MathHelper.ToDegrees(car.Yaw):0.0} course={MathHelper.ToDegrees(car.CourseYaw):0.0} " +
                $"beta={car.RearSlipDegrees:0.0} steer={MathHelper.ToDegrees(car.Steering):0.0} " +
                $"speed={car.SpeedKph:0.0}");
    }
    _ = yaw0; _ = course0;
    return (car, maxSlip, yawTravel, courseTravel, minRadius, maxRadius);
}

var (gyroCar, gyroSlip, gyroYaw, gyroCourse, gyroMinR, gyroMaxR) =
    RunDrift(driftGyro, samples: true);
var (plainCar, plainSlip, plainYaw, plainCourse, _, _) = RunDrift(driftNoGyro);
Console.WriteLine(
    $"gyro: slip={gyroCar.RearSlipDegrees:0.0}deg maxSlip={gyroSlip:0.0} " +
    $"correction={gyroCar.GyroCorrectionDegrees:0.0}deg " +
    $"playerSteer={gyroCar.PlayerSteeringDegrees:0.0}deg " +
    $"effectiveSteer={MathHelper.ToDegrees(gyroCar.Steering):0.0}deg " +
    $"yawTravel={gyroYaw:0}deg courseTravel={gyroCourse:0}deg " +
    $"radius={gyroMinR:0.00}-{gyroMaxR:0.00}m speed={gyroCar.SpeedKph:0.0}km/h");
Console.WriteLine(
    $"no-gyro: slip={plainCar.RearSlipDegrees:0.0}deg maxSlip={plainSlip:0.0} " +
    $"correction={plainCar.GyroCorrectionDegrees:0.0}deg " +
    $"effectiveSteer={MathHelper.ToDegrees(plainCar.Steering):0.0}deg " +
    $"yawTravel={plainYaw:0}deg courseTravel={plainCourse:0}deg " +
    $"speed={plainCar.SpeedKph:0.0}km/h");

Check(gyroSlip > 18 && gyroSlip < 32,
    "held drift angle must be visible (18-32 deg), not a token slip");
Check(MathF.Abs(gyroCar.RearSlipDegrees) > 18,
    "drift angle still held at the end of the sustained turn");
Check(gyroYaw > 170,
    "heading (nose) must keep rotating with the turn, not stay straight");
Check(gyroCourse > 160,
    "course (velocity direction) must keep rotating: trajectory curves");
Check(MathF.Abs(gyroYaw - gyroCourse) < 35,
    "heading and course rotate together, offset only by the drift angle");
Check(gyroMinR > 1.2f && gyroMaxR < 4.5f,
    "held-drift trajectory radius must be a real arc (1.2-4.5 m)");
Check(gyroCar.GyroCorrectionDegrees < -20,
    "gyro must counter-steer hard opposite the rear slip");
Check(MathF.Abs(gyroCar.GyroCorrectionDegrees) <= 28.01f,
    "gyro correction capped by manifest maxCorrectionDegrees");
Check(MathHelper.ToDegrees(gyroCar.Steering) < 0,
    "front wheels visibly counter-steered opposite the turn direction");
Check(plainCar.GyroCorrectionDegrees == 0, "gyro off means no correction");
Check(MathHelper.ToDegrees(plainCar.Steering) > 8,
    "without gyro the wheels stay turned into the corner (no counter-steer)");
Check(plainSlip > gyroSlip + 0.5f,
    "gyro trims/stabilises the drift angle vs no gyro");

float heldDriftSteer = MathHelper.ToDegrees(gyroCar.Steering);
// Recovery: release steering while rolling -> beta unwinds, nose
// realigns with the velocity direction, car straightens progressively.
float slipBeforeRecovery = MathF.Abs(gyroCar.RearSlipDegrees);
for (int i = 0; i < 120; i++)
{
    gyroCar.SetInput(0.5f, 0, 0, 0);
    gyroCar.Update(1f / 60f);
}
Console.WriteLine(
    $"recovery: slip {slipBeforeRecovery:0.0} -> {gyroCar.RearSlipDegrees:0.0}deg " +
    $"effectiveSteer={MathHelper.ToDegrees(gyroCar.Steering):0.0}deg");
Check(MathF.Abs(gyroCar.RearSlipDegrees) < 5,
    "releasing steering must recover grip and straighten the car");

// Onroad unchanged: no slip, heading == course, car turns with steering.
var onroadCar = new PreviewCar(Sample, length, 0, 0, 0.26f, 7.83f,
    onroad, driftGyro, onroad, Surface, 9.81f, Move);
float onroadYaw0 = onroadCar.Yaw;
for (int i = 0; i < 180; i++)
{
    onroadCar.SetInput(1, 0, 0, 1);
    onroadCar.Update(1f / 60f);
}
Console.WriteLine(
    $"onroad: slip={onroadCar.RearSlipDegrees:0.0}deg " +
    $"yawTravel={MathHelper.ToDegrees(onroadCar.Yaw - onroadYaw0):0}deg");
Check(MathF.Abs(onroadCar.RearSlipDegrees) < 0.01f, "onroad has no rear slip");
Check(MathHelper.ToDegrees(onroadCar.Yaw - onroadYaw0) > 60,
    "onroad car still turns with steering");


// ---- Speed-sensitive steering: arc radius grows with speed, no
// instant lateral jump. Constant-speed runs at 0.5 / 1.5 / 3 m/s,
// full lock; samples printed as STEER_SAMPLE for the top-down diagram.
var steerResults = new List<(float Speed, float Lock, float Radius,
    float Lat25, float Lat50, float CourseRate, float TimeToLock)>();
foreach (float targetSpeed in new[] { 0.5f, 1.5f, 3f })
{
    var prof = driftGyro with
    {
        MaxSpeedFactor = targetSpeed / 7.83f,
        AccelerationMps2 = 4f
    };
    var car = new PreviewCar(Sample, length, 0, 0, 0.26f, 7.83f,
        onroad, prof, prof, Surface, 9.81f, Move);
    car.PlaceForCapture(Vector3.Zero, 0);
    for (int i = 0; i < 180; i++) { car.SetInput(1, 0, 0, 0); car.Update(1f / 60f); }
    Vector3 start = car.Position;
    float yaw0 = car.Yaw;
    var right0 = new Vector3(MathF.Cos(yaw0), 0, -MathF.Sin(yaw0));
    float lat25 = 0, lat50 = 0, timeToLock = -1;
    for (int i = 0; i < 120; i++)
    {
        car.SetInput(1, 0, 0, 1);
        car.Update(1f / 60f);
        float t = (i + 1) / 60f;
        float lateral = Vector3.Dot(car.Position - start, right0);
        if (i == 14) lat25 = lateral;
        if (i == 29) lat50 = lateral;
        if (timeToLock < 0 && car.PlayerSteeringDegrees
                >= 0.95f * car.EffectiveMaxSteeringDegrees)
            timeToLock = t;
        if (i % 3 == 0)
            Console.WriteLine(
                $"STEER_SAMPLE v={targetSpeed:0.0} t={t:0.00} " +
                $"x={car.Position.X - start.X:0.000} z={car.Position.Z - start.Z:0.000} " +
                $"yaw={MathHelper.ToDegrees(car.Yaw - yaw0):0.0} " +
                $"course={MathHelper.ToDegrees(car.CourseYaw - yaw0):0.0} " +
                $"steer={car.PlayerSteeringDegrees:0.0} " +
                $"lock={car.EffectiveMaxSteeringDegrees:0.0} " +
                $"beta={car.RearSlipDegrees:0.0}");
    }
    steerResults.Add((targetSpeed, car.EffectiveMaxSteeringDegrees,
        car.TurnRadiusM, lat25, lat50,
        MathF.Abs(car.CourseRateDegreesPerSecond), timeToLock));
    Console.WriteLine(
        $"steering v={targetSpeed:0.0}m/s lock={car.EffectiveMaxSteeringDegrees:0.0}deg " +
        $"timeToLock={timeToLock:0.00}s courseRate={MathF.Abs(car.CourseRateDegreesPerSecond):0}deg/s " +
        $"radius={car.TurnRadiusM:0.00}m lateral@0.25s={lat25:0.000}m @0.5s={lat50:0.000}m");
}
Check(steerResults[0].Radius < steerResults[1].Radius
        && steerResults[1].Radius < steerResults[2].Radius,
    "turn radius must grow with speed (speed-sensitive lock + lateral cap)");
Check(steerResults[0].Lock >= 20 && steerResults[0].Lock <= 35,
    "low-speed drift lock must sit in the real-RC 20-35 deg range");
Check(steerResults[2].Lock < steerResults[0].Lock * 0.75f,
    "effective steering lock must shrink at speed");
Check(steerResults[2].TimeToLock > 0.25f,
    "servo rate limit: full lock must not be instant");
Check(MathF.Abs(steerResults[2].Lat25) < 0.06f,
    "no instant lateral jump in the first 0.25 s at 3 m/s");
Check(MathF.Abs(steerResults[2].Lat50) < 0.20f,
    "lateral displacement builds progressively along the arc");
Check(steerResults[2].CourseRate < 100f,
    "course rate at 3 m/s capped by lateral grip, not ~180 deg/s");

// Stopped: wheels steer, car does not rotate or translate.
var stopped = Create(driftGyro);
stopped.PlaceForCapture(Vector3.Zero, 0);
for (int i = 0; i < 60; i++) { stopped.SetInput(0, 0, 0, 1); stopped.Update(1f / 60f); }
Console.WriteLine(
    $"stopped: steer={stopped.PlayerSteeringDegrees:0.0}deg " +
    $"yaw={MathHelper.ToDegrees(stopped.Yaw):0.00}deg " +
    $"pos=({stopped.Position.X:0.000},{stopped.Position.Z:0.000})");
Check(stopped.PlayerSteeringDegrees >= 20
        && stopped.PlayerSteeringDegrees <= 35,
    "stopped drift lock must sit in the real-RC 20-35 deg range");
Check(MathF.Abs(MathHelper.ToDegrees(stopped.Yaw)) < 0.5f,
    "stopped car must not rotate");
Check(stopped.Position.Length() < 0.01f, "stopped car must not translate");

// Reverse still works.
var reverse = Create(driftGyro);
reverse.SetInput(0, 0, 1, 0);
for (int i = 0; i < 60; i++) reverse.Update(1f / 60f);
Vector3 reverseStart = reverse.Position;
reverse.Update(1f / 60f);
Check(Vector3.Dot(reverse.Position - reverseStart, reverse.Forward) < 0,
    "Reverse moves backward");

// Wheel pose rigidity (existing checks).
var pivot = new Vector3(0.08f, 0.0342f, 0.1285f);
const float wheelRadius = 0.0342f;
foreach (float distance in new[] { -0.15f, 0f, 0.15f })
foreach (float steering in new[] { -0.28f, 0f, 0.28f })
{
    var pose = RcWheelPose.Create(true, true, distance, wheelRadius, steering, pivot);
    Check(Vector3.Distance(Vector3.Transform(Vector3.Zero, pose), pivot) < 0.00001f,
        "Wheel center must remain fixed");
}
// Visual wheel steering: the angle baked into the pose matrix must
// equal the effective steering (Ackermann-split per front wheel),
// with the inner wheel steering more, rear wheels not steering, and
// spin not contaminating the steering axis. Regression for "front
// wheels do not perform the curve animation" in onroad and drift.
float PoseSteeringDegrees(bool steer, float steeringDeg, Vector3 wheelPivot)
{
    var pose = RcWheelPose.Create(true, steer, 0.37f, wheelRadius,
        MathHelper.ToRadians(steeringDeg), wheelPivot, 0.26f, 0.166f);
    var axle = Vector3.TransformNormal(Vector3.UnitX, pose);
    return MathHelper.ToDegrees(MathF.Atan2(-axle.Z, axle.X));
}
var frontLeft = new Vector3(-0.083f, 0.0325f, -0.13f);
var frontRight = new Vector3(0.083f, 0.0325f, -0.13f);
var rearLeft = new Vector3(-0.083f, 0.0325f, 0.13f);
foreach (float effective in new[]
    { MathHelper.ToDegrees(onroadCar.Steering),
      heldDriftSteer, 25f, -25f, 29f, -29f })
{
    float inner = PoseSteeringDegrees(true, effective,
        effective >= 0 ? frontLeft : frontRight);
    float outer = PoseSteeringDegrees(true, effective,
        effective >= 0 ? frontRight : frontLeft);
    Console.WriteLine(
        $"wheelPose effective={effective:0.0}deg inner={inner:0.0}deg " +
        $"outer={outer:0.0}deg rear={PoseSteeringDegrees(false, effective, rearLeft):0.0}deg");
    Check(MathF.Sign(inner) == MathF.Sign(effective)
        && MathF.Abs(inner) > MathF.Abs(effective),
        "inner front wheel must visibly steer past the centre angle");
    Check(MathF.Sign(outer) == MathF.Sign(effective)
        && MathF.Abs(outer) < MathF.Abs(effective)
        && MathF.Abs(outer) > MathF.Abs(effective) * 0.7f,
        "outer front wheel steers less (Ackermann), same direction");
    Check(MathF.Abs(PoseSteeringDegrees(false, effective, rearLeft)) < 0.01f,
        "rear wheels must not steer");
}
Check(MathF.Abs(RcWheelPose.WheelSteeringAngle(
        MathHelper.ToRadians(10), frontLeft, 0, 0)
    - MathHelper.ToRadians(10)) < 0.0001f,
    "without geometry data the centre angle is used unchanged");


// ---- Direction-change (reversal) response: sustained full lock
// right, then full lock left. Regression for the perceived steering
// delay: with symmetric rates the course rate needed 1.3-1.9 s just
// to stop curving the old way (jerk limit 55-65 deg/s^2 against a
// ~85-110 deg/s turn rate, servo crossing the whole throw at
// 26-36 deg/s, beta capped at 1.05 rad/s). Asymmetric reversal
// rates must flip steer/course/beta signs promptly, while the
// initial entry from straight stays progressive (asserted above).
(float SteerCross, float CourseCross, float BetaCross, PreviewCar Car)
    RunReversal(VehicleDriveProfile prof, float targetSpeed, string label)
{
    var p = prof with { MaxSpeedFactor = targetSpeed / 7.83f,
        AccelerationMps2 = 4f };
    var car = new PreviewCar(Sample, length, 0, 0, 0.26f, 7.83f,
        onroad, p, p, Surface, 9.81f, Move);
    car.PlaceForCapture(Vector3.Zero, 0);
    for (int i = 0; i < 240; i++) { car.SetInput(1, 0, 0, 0); car.Update(1f/60f); }
    for (int i = 0; i < 180; i++) { car.SetInput(1, 0, 0, 1); car.Update(1f/60f); }
    float steer0 = car.PlayerSteeringDegrees;
    float course0 = car.CourseRateDegreesPerSecond;
    float beta0 = car.RearSlipDegrees;
    float steerCross = -1, courseCross = -1, betaCross = -1;
    for (int i = 0; i < 180; i++)
    {
        float prevSteer = car.PlayerSteeringDegrees;
        float prevCourse = car.CourseRateDegreesPerSecond;
        float prevBeta = car.RearSlipDegrees;
        car.SetInput(1, 0, 0, -1);
        car.Update(1f/60f);
        float t = (i + 1) / 60f;
        if (steerCross < 0 && prevSteer > 0 && car.PlayerSteeringDegrees <= 0)
            steerCross = t;
        if (courseCross < 0 && prevCourse > 0
                && car.CourseRateDegreesPerSecond <= 0)
            courseCross = t;
        if (betaCross < 0 && MathF.Abs(beta0) > 1
                && beta0 * car.RearSlipDegrees <= 0)
            betaCross = t;
        if (i % 3 == 0)
            Console.WriteLine(
                $"REVERSAL_SAMPLE {label} v={targetSpeed:0.0} t={t:0.00} " +
                $"steer={car.PlayerSteeringDegrees:0.0} " +
                $"courseRate={car.CourseRateDegreesPerSecond:0} " +
                $"beta={car.RearSlipDegrees:0.0} " +
                $"yawRate={car.YawRateDegreesPerSecond:0}");
    }
    Console.WriteLine(
        $"reversal {label} v={targetSpeed:0.0}m/s steer {steer0:0.0}deg " +
        $"courseRate {course0:0}deg/s beta {beta0:0.0}deg -> " +
        $"steerCross={steerCross:0.00}s courseCross={courseCross:0.00}s " +
        $"betaCross={betaCross:0.00}s finalBeta={car.RearSlipDegrees:0.0}deg");
    return (steerCross, courseCross, betaCross, car);
}
foreach (float v in new[] { 1f, 2f })
{
    var r = RunReversal(onroad, v, "onroad");
    Check(r.SteerCross > 0 && r.SteerCross < 0.45f,
        $"onroad {v} m/s: wheels must cross centre promptly on reversal");
    Check(r.CourseCross > 0 && r.CourseCross < 0.9f,
        $"onroad {v} m/s: course must stop curving the old way promptly");
}
foreach (float v in new[] { 1f, 2f, 3f })
{
    var r = RunReversal(driftGyro, v, "drift");
    Check(r.SteerCross > 0 && r.SteerCross < 0.45f,
        $"drift {v} m/s: wheels must cross centre promptly on reversal");
    Check(r.CourseCross > 0 && r.CourseCross < 0.9f,
        $"drift {v} m/s: course must stop curving the old way promptly");
    if (v >= 3f)
    {
        Check(r.BetaCross > 0 && r.BetaCross < 0.7f,
            "drift flick: beta must swap sign promptly");
        Check(r.Car.RearSlipDegrees > 8,
            "drift flick: opposite drift angle re-established, no spin-out");
    }
}


// ---- Localization: system culture detection, en-US fallback, override
// and resx strings. pt-BR system -> pt-BR; any other system culture
// (en-US, es-ES, pt-PT) -> en-US fallback; explicit override wins and
// persists to the settings file, applied immediately.
{
    Check(CultureResolver.Resolve(LanguageOverride.Auto,
        CultureInfo.GetCultureInfo("pt-BR")).Name == "pt-BR",
        "pt-BR system culture must resolve to pt-BR");
    Check(CultureResolver.Resolve(LanguageOverride.Auto,
        CultureInfo.GetCultureInfo("en-US")).Name == "en-US",
        "en-US system culture must resolve to en-US");
    Check(CultureResolver.Resolve(LanguageOverride.Auto,
        CultureInfo.GetCultureInfo("es-ES")).Name == "en-US",
        "non-pt-BR system culture must fall back to en-US");
    Check(CultureResolver.Resolve(LanguageOverride.Auto,
        CultureInfo.GetCultureInfo("pt-PT")).Name == "en-US",
        "pt-PT is not pt-BR: must fall back to en-US");
    Check(CultureResolver.Resolve(LanguageOverride.English,
        CultureInfo.GetCultureInfo("pt-BR")).Name == "en-US",
        "en-US override must ignore a pt-BR system");
    Check(CultureResolver.Resolve(LanguageOverride.PortugueseBrazil,
        CultureInfo.GetCultureInfo("es-ES")).Name == "pt-BR",
        "pt-BR override must ignore the system culture");

    string settings = Path.Combine(Path.GetTempPath(),
        "monorc-localization-test-" + Guid.NewGuid().ToString("N") + ".json");
    var loc = new LocalizationService(settingsPath: settings,
        systemCulture: CultureInfo.GetCultureInfo("es-ES"));
    Check(loc.Culture.Name == "en-US", "es-ES system starts on en-US fallback");
    Check(loc.Get("MenuGarage") == "Garage", "en-US resx menu string");
    Check(loc.Get("MenuOptions") == "Options", "en-US resx options string");
    loc.SetOverride(LanguageOverride.PortugueseBrazil);
    Check(loc.Culture.Name == "pt-BR", "override applies immediately");
    Check(loc.Get("MenuGarage") == "Garagem", "pt-BR resx menu string");
    Check(loc.Get("MenuRace") == "Corrida", "pt-BR resx race string");
    Check(loc.Get("MenuEvents") == "Eventos", "pt-BR resx events string");
    Check(loc.Get("MenuOptions") == "Ajustes", "pt-BR resx settings string (Ajustes, no diacritics for Vegapunk)");
    Check(loc.Get("MenuExit") == "Sair", "pt-BR resx exit string");
    var reloaded = new LocalizationService(settingsPath: settings,
        systemCulture: CultureInfo.GetCultureInfo("en-US"));
    Check(reloaded.Override == LanguageOverride.PortugueseBrazil
        && reloaded.Culture.Name == "pt-BR",
        "override persists in the settings file across launches");
    reloaded.SetOverride(LanguageOverride.Auto);
    Check(reloaded.Culture.Name == "en-US",
        "back to auto follows the (en-US) system again");
    File.Delete(settings);
    Console.WriteLine("localization: pt-BR/en-US/es-ES fallback + override + persistence OK");
}

// ---- Test-scene-only shortcuts: B (shell) and O/D (Onroad/Drift)
// must work only in the test scene. In every normal-flow state they
// are inert, including not counting as "any key" to skip
// splash/title/intro.
{
    foreach (GameFlowState state in Enum.GetValues<GameFlowState>())
    {
        bool expected = state == GameFlowState.Test;
        Check(GameFlowGate.TestSceneShortcutsEnabled(state) == expected,
            $"test shortcuts enabled only in Test state, not {state}");
    }
    foreach (Keys key in new[] { Keys.B, Keys.O, Keys.D })
        Check(GameFlowGate.IsTestSceneOnlyKey(key),
            $"{key} is a test-scene-only key");
    foreach (Keys key in new[] { Keys.Space, Keys.Enter, Keys.Escape,
             Keys.Up, Keys.Down, Keys.Left, Keys.Right, Keys.W, Keys.S })
        Check(!GameFlowGate.IsTestSceneOnlyKey(key),
            $"{key} is not a test-scene-only key");
    // Simulated input in normal-flow states: B/O/D alone never skip.
    foreach (Keys key in new[] { Keys.B, Keys.O, Keys.D })
        Check(!GameFlowGate.AnySkipKeyPressed(
                new[] { key }, Array.Empty<Keys>()),
            $"{key} alone must not skip splash/title/intro");
    Check(!GameFlowGate.AnySkipKeyPressed(
            new[] { Keys.B, Keys.O, Keys.D }, Array.Empty<Keys>()),
        "B+O+D together must not skip splash/title/intro");
    Check(GameFlowGate.AnySkipKeyPressed(
            new[] { Keys.Space }, Array.Empty<Keys>()),
        "Space still skips splash/title/intro");
    Check(GameFlowGate.AnySkipKeyPressed(
            new[] { Keys.B, Keys.Space }, new[] { Keys.B }),
        "a fresh non-test key skips even while B is held");
    Check(!GameFlowGate.AnySkipKeyPressed(
            new[] { Keys.Space }, new[] { Keys.Space }),
        "a held key does not re-trigger skip");
    Console.WriteLine("test-scene gate: B/O/D inert outside --test OK");
}

Console.WriteLine("PreviewCar gyro/drift tests passed.");
