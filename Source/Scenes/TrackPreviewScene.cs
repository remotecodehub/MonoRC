using System;
using System.IO;
using System.Text.Json;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Content;
using Microsoft.Xna.Framework.Graphics;

namespace MonoRC.Scenes;

internal sealed class TrackPreviewScene : IDisposable
{
    private const string Track = "Tracks/drift-race-track/Runtime/";
    private static readonly string[] Layers = { "grass", "asphalt", "dirt", "metal", "decals", "foliage" };
    private readonly GraphicsDevice _device;
    private readonly StaticMesh[] _meshes = new StaticMesh[Layers.Length];
    private readonly Texture2D[] _textures = new Texture2D[Layers.Length];
    private readonly BasicEffect _lit;
    private readonly AlphaTestEffect _cutout;
    private readonly TrackPhysics _physics;
    private readonly BodyShell[] _shells;
    private int _shellIndex;
    private BodyShell _shell => _shells[_shellIndex];
    public string ShellName => _shell.Name;
    public int ShellCount => _shells.Length;
    public int ShellIndex => _shellIndex;
    // Two angles (front 3/4, rear 3/4) per catalogue shell, all four
    // chassis side by side in every frame.
    public int ShellCaptureShotCount => _shells.Length * 2;
    private bool _shellCapture;
    private int _shellCaptureShot;
    private bool _wheelCapture;
    // First-person eye height above the ground/car origin. Raised
    // from 0.13 m (at/below the Audi shell roof, ~0.163 m) to
    // 0.17 m: just over the shell/hood line without floating.
    private const float FirstPersonEyeHeightM = 0.17f;
    private const float FirstPersonTargetHeightM = 0.075f;
    public float ControlledSteeringDegrees =>
        MathHelper.ToDegrees(Controlled.Steering);
    public float ControlledPlayerSteeringDegrees =>
        Controlled.PlayerSteeringDegrees;
    public float ControlledGyroCorrectionDegrees =>
        Controlled.GyroCorrectionDegrees;

    // Four manifest-driven cars race the automatic route side by side.
    // Arrow keys (or W/S/A/X) hand the selected car to the player while
    // the other cars KEEP racing automatically. Tab cycles the
    // controlled car (the released one returns to the automatic race).
    // After 10 s without drive input the controlled car also rejoins.
    private sealed record Racer(RcCar Car, PreviewCar Preview, float Lane)
    {
        public CarCollisionShape Shape { get; set; }
    }
    private readonly Racer[] _racers;
    private int _selected;
    private bool _manualMode;
    private Racer Selected => _racers[_selected];
    private PreviewCar Controlled => Selected.Preview;
    private Racer Leader
    {
        get
        {
            var leader = _racers[0];
            foreach (var racer in _racers)
                if (racer.Preview.RaceDistance > leader.Preview.RaceDistance)
                    leader = racer;
            return leader;
        }
    }
    public string ControlledCar => Selected.Car.Name;
    public string LeaderCar => Leader.Car.Name;

    private readonly Vector3[] _route;
    private readonly float[] _distance;
    private readonly float _length;
    private const float ResumeAfterIdle = 10f;
    private const float StartTravel = 1.2f;
    private float _clock, _shotTime, _driveIdleTime;
    private bool _driveInputActive;
    private int _shot;
    private Vector3 _cameraPosition, _cameraTarget;
    public bool Paused { get; set; }
    public string DriveMode => _manualMode
        ? $"Manual \u00b7 {Controlled.ProfileName}{(Controlled.GyroActive ? $" \u00b7 gyro {Controlled.GyroCorrectionDegrees:+0;-0;0}\u00b0" : "")}{(Controlled.IsReversing ? " \u00b7 R\u00c9" : "")} \u00b7 outros no autom\u00e1tico"
        : $"Corrida autom\u00e1tica \u00b7 l\u00edder {LeaderCar}";
    public string ShotName => new[] { "Aérea", "Acompanhamento", "Curva", "Panorâmica", "Follow Person", "First Person", "Top-down drift" }[_shot];
    public string SurfaceName => Controlled.SurfaceName;
    public float SpeedKph => Controlled.SpeedKph;
    public float MaximumSpeedKph => Controlled.MaximumSpeedKph;

    public TrackPreviewScene(GraphicsDevice device, ContentManager content)
    {
        _device = device;
        for (int i = 0; i < Layers.Length; i++)
        {
            _meshes[i] = new StaticMesh(device, Track + Layers[i] + ".mesh");
            _textures[i] = content.Load<Texture2D>(Track + Layers[i]);
        }
        _physics = new TrackPhysics();
        using (var stream = TitleContainer.OpenStream("Content/" + Track + "route.json"))
            _route = JsonSerializer.Deserialize(stream, RouteJsonContext.Default.Route) is { } points
                ? Array.ConvertAll(points, p => new Vector3(p[0], p[1], p[2]))
                : throw new InvalidDataException("Missing preview route");
        _distance = new float[_route.Length + 1];
        for (int i = 0; i < _route.Length; i++)
            _distance[i + 1] = _distance[i] + Vector3.Distance(_route[i], _route[(i + 1) % _route.Length]);
        _length = _distance[^1];

        (_shells, _shellIndex) = BodyShell.LoadCatalog(device, content);
        Racer MakeRacer(string root, string name, float lane)
        {
            var car = new RcCar(device, content, root, name);
            // Collision follows the mounted body shell envelope
            // (generated in shell.json), not just the chassis capsule.
            var shape = _shell.CollisionFor(car); // refreshed on shell toggle
            var preview = new PreviewCar(Sample, _length, StartTravel, lane,
                car.Wheelbase, car.NoLoadSpeedMps, car.Onroad, car.Drift,
                car.DefaultProfile, _physics.Sample, _physics.GravityMps2,
                (from, to, forward) =>
                {
                    bool hit = _physics.MoveCapsule(from, to, forward,
                        _shell.CollisionFor(car),
                        out var position, out var normal);
                    return (hit, position, normal);
                });
            return new Racer(car, preview, lane) { Shape = shape };
        }
        // Side-by-side start, opposite lanes; each car races at the pace of
        // its own manifest profile/powertrain, so overtakes happen naturally.
        _racers = new[]
        {
            MakeRacer("Cars/TT02/Runtime/", "TT02", -0.3f),
            MakeRacer("Cars/FlyingFish/Runtime/", "FlyingFish", -0.1f),
            MakeRacer("Cars/M07Concept/Runtime/", "M07Concept", 0.1f),
            MakeRacer("Cars/KyoshoFazerMk2Fz02/Runtime/", "KyoshoFazerMk2Fz02", 0.3f),
        };

        _lit = new BasicEffect(device)
        {
            TextureEnabled = true,
            LightingEnabled = true,
            AmbientLightColor = new Vector3(0.52f),
            SpecularColor = new Vector3(0.08f),
            SpecularPower = 16
        };
        _lit.DirectionalLight0.Enabled = true;
        _lit.DirectionalLight0.Direction = Vector3.Normalize(new Vector3(-0.5f, -1f, 0.35f));
        _lit.DirectionalLight0.DiffuseColor = new Vector3(0.65f, 0.62f, 0.57f);
        _cutout = new AlphaTestEffect(device)
        {
            AlphaFunction = CompareFunction.Greater,
            ReferenceAlpha = 90
        };
        UpdatePose(0, true);
    }

    // Car-car capsule collision for every mode combination
    // (automatic/automatic, manual/automatic): separate the capsules
    // and exchange the normal velocity component with low restitution,
    // so cars push and bounce slightly instead of passing through.
    private void ResolveCarCollision()
    {
        for (int i = 0; i < _racers.Length; i++)
        for (int j = i + 1; j < _racers.Length; j++)
        {
            var a = _racers[i];
            var b = _racers[j];
            if (!CarCollision.CapsuleOverlap(
                    a.Preview.Position, a.Preview.Forward, a.Shape,
                    b.Preview.Position, b.Preview.Forward, b.Shape,
                    out var normal, out float penetration))
                continue;
            float restitution = (a.Shape.Restitution
                + b.Shape.Restitution) / 2f;
            float relative = Vector3.Dot(
                b.Preview.Velocity - a.Preview.Velocity, normal);
            var impulse = relative < 0
                ? normal * (-(1f + restitution) * relative / 2f)
                : Vector3.Zero;
            a.Preview.ApplyCollision(-normal * (penetration / 2f), -impulse);
            b.Preview.ApplyCollision(normal * (penetration / 2f), impulse);
        }
    }

    // Track barriers for cars that are not sweeping their motion
    // (automatic route pose, or just pushed by the other car): push
    // the capsule out of the obstacle mesh and slide along it. The
    // manual car already sweeps in PreviewCar via MoveCapsule.
    private void ResolveTrackCollision()
    {
        foreach (var racer in _racers)
        {
            if (_physics.ResolveObstacle(racer.Preview.Position,
                    racer.Preview.Forward, racer.Shape,
                    out var corrected, out var normal))
                racer.Preview.ApplyTrackCorrection(
                    corrected - racer.Preview.Position, normal);
        }
    }

    private Vector3 Sample(float distance)
    {
        distance = ((distance % _length) + _length) % _length;
        int i = Array.BinarySearch(_distance, distance);
        if (i < 0) i = ~i - 1;
        i = Math.Clamp(i, 0, _route.Length - 1);
        float span = _distance[i + 1] - _distance[i];
        float t = span > 0.00001f ? (distance - _distance[i]) / span : 0;
        return Vector3.Lerp(_route[i], _route[(i + 1) % _route.Length], t);
    }

    public void Reset()
    {
        _clock = _shotTime = _driveIdleTime = 0;
        _driveInputActive = false;
        _manualMode = false;
        foreach (var racer in _racers)
            racer.Preview.Reset(StartTravel);
        _shot = 0;
        UpdatePose(0, true);
    }

    public void SetShot(int shot)
    {
        _shot = Math.Clamp(shot, 0, 6);
        _shotTime = 0;
        UpdatePose(0, true);
    }

    // Deterministic drift-capture setup (env-gated in MonoRCGame):
    // FlyingFish (drift default) under manual control, the other cars
    // parked far along the route so the capture shows one clean drift.
    public void PrepareDriftCapture()
    {
        _selected = 1; // FlyingFish
        _racers[0].Preview.Reset(StartTravel + 25f);
        _racers[2].Preview.Reset(StartTravel + 40f);
        _racers[3].Preview.Reset(StartTravel + 55f);
        _racers[1].Preview.Reset(StartTravel);
        EnterManual(keepSpeed: false);
        // Open infield area: a full-lock held drift circles with a
        // ~3-4 m radius and must not end against a barrier mid-capture.
        _racers[1].Preview.PlaceForCapture(new Vector3(-13f, 0, 12f), 0f);
        SetShot(6); // fixed-north top-down: heading vs course readable
    }

    // Deterministic body-shell validation capture (env-gated in
    // MonoRCGame): the four cars parked side by side in an open area,
    // camera stepping through fixed angles so shell fit per car
    // (arches vs wheels, mount height, proportions) can be inspected.
    public void PrepareShellCapture()
    {
        _shellCapture = true;
        _manualMode = true;
        for (int i = 0; i < _racers.Length; i++)
        {
            _racers[i].Preview.Reset(StartTravel);
            _racers[i].Preview.PlaceForCapture(
                new Vector3(-13f + (i - (_racers.Length - 1) / 2f) * 0.62f, 0, 12f), 0f);
        }
        SetShellCaptureShot(0);
    }

    public void SetShellCaptureShot(int shot)
    {
        _shellCaptureShot = shot;
        // Shot pairs per catalogue shell: even = front 3/4, odd = rear
        // 3/4, with TT02 / FlyingFish / M07Concept / KyoshoFazerMk2Fz02 side by side, so
        // every shell is validated mounted on all four chassis.
        SetShellIndex((shot / 2) % _shells.Length);
        var center = new Vector3(-13f, 0.07f, 12f);
        (Vector3 pos, Vector3 target) = (shot % 2) switch
        {
            // Pulled back from the 3-car framing so all four chassis fit.
            0 => (center + new Vector3(1.08f, 0.64f, -1.42f), center),
            _ => (center + new Vector3(-1.08f, 0.64f, 1.42f), center),
        };
        _cameraPosition = pos;
        _cameraTarget = target;
    }

    // Deterministic wheel-steering / first-person validation capture
    // (env-gated in MonoRCGame): frozen poses with known steering
    // input per profile/direction so the front-wheel angle can be
    // inspected close-up, plus first-person shots per shell.
    public void PrepareWheelCapture()
    {
        _wheelCapture = true;
        _manualMode = true;
        SetWheelCaptureShot(0);
    }

    public void SetWheelCaptureShot(int shot)
    {
        // Shots 0-2: TT02/FlyingFish/M07Concept, onroad full lock
        // left, close on the front axle. Shot 3: FlyingFish onroad
        // full lock right. Shots 4/5: held drift left (FlyingFish) /
        // right (M07Concept) with gyro counter-steer. Shots 6/7:
        // first person with Audi / RX-7 shell.
        if (shot >= 6 && shot <= 7 || shot == 9)
        {
            _selected = 1;
            SetShellIndex(shot == 7 ? 1 : 0);
            for (int i = 0; i < _racers.Length; i++)
            {
                _racers[i].Preview.Reset(StartTravel);
                _racers[i].Preview.PlaceForCapture(
                    new Vector3(-13f + (i - (_racers.Length - 1) / 2f) * 0.62f, 0, 12f), 0f);
            }
            var focus = Controlled;
            float eyeHeight = shot == 9 ? 0.13f : FirstPersonEyeHeightM;
            _cameraPosition = focus.Position + focus.Forward * 0.18f
                + Vector3.Up * eyeHeight;
            _cameraTarget = focus.Position + focus.Forward * 1.5f
                + Vector3.Up * FirstPersonTargetHeightM;
            return;
        }
        SetShellIndex(0);
        _selected = shot switch { 0 => 0, 2 => 2, 5 => 2, 8 => 0, _ => 1 };
        float direction = shot == 8 ? 0f : shot is 3 or 5 ? -1f : 1f;
        bool drift = shot is 4 or 5;
        for (int i = 0; i < _racers.Length; i++)
        {
            var preview = _racers[i].Preview;
            preview.Reset(StartTravel);
            preview.PlaceForCapture(
                new Vector3(-13f + (i - (_racers.Length - 1) / 2f) * 0.62f, 0, 12f), 0f);
            preview.SelectProfile(drift);
        }
        var car = Controlled;
        car.SetInput(drift ? 1f : 0f, 0f, 0f, direction);
        int steps = drift ? 420 : 90;
        for (int step = 0; step < steps; step++)
            car.Update(1f / 60f);
        var side = Vector3.Normalize(Vector3.Cross(Vector3.Up, car.Forward));
        float sideSign = direction == 0 ? 1f : direction;
        var innerWheel = car.Position
            + car.Forward * (_racers[_selected].Car.Wheelbase * 0.5f)
            + side * sideSign * 0.083f + Vector3.Up * 0.035f;
        _cameraPosition = innerWheel + car.Forward * 0.30f
            + side * sideSign * 0.30f + Vector3.Up * 0.16f;
        _cameraTarget = innerWheel;
    }


    // Opening cinematic: every car in Drift profile racing the route
    // automatically; MonoRCGame advances it in slow motion under the
    // scratched title. Pre-warmed so the cars are already moving and
    // sliding when the intro becomes visible.
    public void PrepareIntro()
    {
        _manualMode = false;
        _driveInputActive = false;
        foreach (var racer in _racers)
        {
            racer.Preview.Reset(StartTravel);
            racer.Preview.SelectProfile(drift: true);
        }
        _shot = 1; // chase view: drift angle readable
        _shotTime = 0;
        for (int i = 0; i < 600; i++)
            Update(1f / 60f);
        _shot = 1;
        _shotTime = 0;
        UpdatePose(0, true);
    }

    // Main-menu backdrop: automatic race keeps running behind the menu
    // (default profiles restored after the intro).
    public void PrepareMenuBackground()
    {
        _manualMode = false;
        _driveInputActive = false;
        foreach (var racer in _racers)
            racer.Preview.SelectProfile(drift: racer.Car.Name == "FlyingFish");
        _shot = 2;
        _shotTime = 0;
        UpdatePose(0, true);
    }

    public void NextCamera()
    {
        _shot = _manualMode
            ? (_shot == 4 ? 5 : 4)
            : (_shot + 1) % 6;
        _shotTime = 0;
        UpdatePose(0, true);
    }

    // Nearest route distance to a world position, for rejoining the race.
    private float NearestRouteDistance(Vector3 position)
    {
        float nearestDistance = 0;
        float nearestSquared = float.PositiveInfinity;
        for (int i = 0; i < _route.Length; i++)
        {
            var start = _route[i];
            var end = _route[(i + 1) % _route.Length];
            var segment = end - start;
            float segmentLengthSquared = segment.LengthSquared();
            float t = segmentLengthSquared > 0.000001f
                ? Math.Clamp(Vector3.Dot(position - start, segment) / segmentLengthSquared, 0, 1)
                : 0;
            var closest = start + segment * t;
            float squared = Vector3.DistanceSquared(position, closest);
            if (squared < nearestSquared)
            {
                nearestSquared = squared;
                nearestDistance = _distance[i] + MathF.Sqrt(segmentLengthSquared) * t;
            }
        }
        return nearestDistance;
    }

    private void EnterManual(bool keepSpeed)
    {
        _manualMode = true;
        for (int i = 0; i < _racers.Length; i++)
        {
            if (i == _selected)
                _racers[i].Preview.TakeControl(keepSpeed);
            else if (_racers[i].Preview.IsManual)
                // Released car returns to the automatic race from where
                // it is; a car already automatic simply keeps racing.
                _racers[i].Preview.ResumeAutomatic(
                    NearestRouteDistance(_racers[i].Preview.Position));
        }
        _shot = 4;
        _shotTime = 0;
        _driveIdleTime = 0;
        UpdatePose(0, true);
    }

    // Tab: cycle the controlled car among the four. Pressing Tab during the automatic
    // race also hands the newly selected car to the player; the other
    // car keeps racing automatically either way.
    public void ToggleCar()
    {
        _selected = (_selected + 1) % _racers.Length;
        EnterManual(keepSpeed: true);
    }

    // B: cycle the mounted body shell through the whole catalogue
    // (default Audi first); collision shapes follow the newly mounted
    // shell envelope.  Shells bind to no chassis.
    public void ToggleShell() => SetShellIndex(_shellIndex + 1);

    public void SetShellIndex(int index)
    {
        _shellIndex = ((index % _shells.Length) + _shells.Length)
            % _shells.Length;
        foreach (var racer in _racers)
            racer.Shape = _shell.CollisionFor(racer.Car);
    }

    public void SetDriveInput(float acceleration, float brake, float reverse, float steering)
    {
        _driveInputActive = acceleration > 0.001f || brake > 0.001f
            || reverse > 0.001f || MathF.Abs(steering) > 0.001f;
        if (_driveInputActive)
        {
            _driveIdleTime = 0;
            if (!_manualMode)
                EnterManual(keepSpeed: true);
        }
        Controlled.SetInput(acceleration, brake, reverse, steering);
    }

    public void SelectDriveProfile(bool drift) => Controlled.SelectProfile(drift);

    public void Update(float elapsed)
    {
        if (Paused || _wheelCapture) return;
        elapsed = Math.Clamp(elapsed, 0, 0.1f);
        foreach (var racer in _racers)
            racer.Preview.Update(elapsed);
        ResolveCarCollision();
        ResolveTrackCollision();
        ResolveCarCollision();
        _clock += elapsed;
        if (_manualMode)
        {
            _shotTime = 0;
            if (_driveInputActive)
                _driveIdleTime = 0;
            else
                _driveIdleTime += elapsed;

            if (_driveIdleTime >= ResumeAfterIdle)
            {
                ResumeRaceAtNearestPoint();
                _driveIdleTime = 0;
                _shotTime = 0;
            }
        }
        else
        {
            _shotTime += elapsed;
            if (_shotTime >= 9) NextCamera();
        }
        UpdatePose(elapsed, false);
    }

    private void ResumeRaceAtNearestPoint()
    {
        // Only the controlled car rejoins; the others never left the race.
        Controlled.ResumeAutomatic(NearestRouteDistance(Controlled.Position));
        _manualMode = false;
        _shot = 0;
    }

    private void UpdatePose(float elapsed, bool snap)
    {
        if (_shellCapture) return;
        // Automatic race: cameras follow the leader. Manual: the selected car.
        var focus = _manualMode ? Controlled : Leader.Preview;
        var carPosition = focus.Position;
        var forward = focus.Forward;
        var side = Vector3.Normalize(Vector3.Cross(Vector3.Up, forward));
        var ahead = carPosition + forward * 0.55f;
        Vector3 position, target;
        switch (_shot)
        {
            case 0:
                // Slowly orbit above the car and the surrounding bends.
                float angle = _clock * 0.32f;
                position = carPosition + new Vector3(5 * MathF.Cos(angle), 8, 5 * MathF.Sin(angle));
                target = Vector3.Lerp(carPosition, ahead, 0.5f);
                break;
            case 1:
                position = carPosition - forward * 1.15f + side * 0.45f + Vector3.Up * 0.72f;
                target = ahead + Vector3.Up * 0.12f;
                break;
            case 2:
                // A drifting roadside view, looking toward the moving car.
                position = carPosition + forward * 1.5f + side * (2.1f + 0.3f * MathF.Sin(_clock));
                position.Y = 1.5f;
                target = carPosition + Vector3.Up * 0.12f;
                break;
            case 4:
                position = carPosition - forward * 0.85f + Vector3.Up * 0.38f;
                target = carPosition + forward * 0.3f + Vector3.Up * 0.06f;
                break;
            case 5:
                position = carPosition + forward * 0.18f
                    + Vector3.Up * FirstPersonEyeHeightM;
                target = carPosition + forward * 1.5f
                    + Vector3.Up * FirstPersonTargetHeightM;
                break;
            case 6:
                // Fixed-north top-down (drift validation capture): the
                // camera does not rotate with the car, so heading vs
                // travel direction and counter-steer are readable.
                position = carPosition + new Vector3(0, 1.7f, -0.5f);
                target = carPosition;
                break;
            default:
                position = carPosition + new Vector3(8 * MathF.Cos(_clock * 0.18f), 12, 8 * MathF.Sin(_clock * 0.18f));
                target = carPosition;
                break;
        }
        float blend = snap ? 1 : 1 - MathF.Exp(-3.5f * elapsed);
        _cameraPosition = Vector3.Lerp(_cameraPosition, position, blend);
        _cameraTarget = Vector3.Lerp(_cameraTarget, target, blend);
    }

    public void Draw()
    {
        _device.Clear(new Color(153, 193, 222));
        _device.DepthStencilState = DepthStencilState.Default;
        _device.RasterizerState = RasterizerState.CullNone;
        _device.BlendState = BlendState.Opaque;
        _device.SamplerStates[0] = SamplerState.LinearWrap;
        var view = Matrix.CreateLookAt(_cameraPosition, _cameraTarget, Vector3.Up);
        var projection = Matrix.CreatePerspectiveFieldOfView(MathHelper.ToRadians(48),
            _device.Viewport.AspectRatio, 0.025f, 100f);
        _lit.View = _cutout.View = view;
        _lit.Projection = _cutout.Projection = projection;
        for (int i = 0; i < Layers.Length; i++)
        {
            if (i >= 4)
            {
                _cutout.World = Matrix.Identity;
                _cutout.Texture = _textures[i];
                foreach (var pass in _cutout.CurrentTechnique.Passes)
                {
                    pass.Apply();
                    _meshes[i].Draw(_device);
                }
            }
            else
            {
                _lit.World = Matrix.Identity;
                _lit.Texture = _textures[i];
                _lit.DiffuseColor = i == 2 ? new Vector3(0.55f) : Vector3.One;
                foreach (var pass in _lit.CurrentTechnique.Passes)
                {
                    pass.Apply();
                    _meshes[i].Draw(_device);
                }
            }
        }
        foreach (var racer in _racers)
            DrawCar(racer);
    }

    private void DrawCar(Racer racer)
    {
        var preview = racer.Preview;
        var surface = _physics.Sample(preview.Position);
        var forward = preview.Forward;
        float aheadHeight = _physics.Sample(preview.Position + forward * 0.13f).Height;
        float behindHeight = _physics.Sample(preview.Position - forward * 0.13f).Height;
        float leftHeight = _physics.Sample(preview.Position + Vector3.Transform(Vector3.Left * 0.08f,
            Matrix.CreateRotationY(preview.Yaw))).Height;
        float rightHeight = _physics.Sample(preview.Position + Vector3.Transform(Vector3.Right * 0.08f,
            Matrix.CreateRotationY(preview.Yaw))).Height;
        float pitch = MathF.Atan2(aheadHeight - behindHeight, 0.26f);
        float roll = MathF.Atan2(rightHeight - leftHeight, 0.16f);
        var world = Matrix.CreateRotationY(racer.Car.RootYawOffset + preview.Yaw)
            * Matrix.CreateRotationX(-pitch) * Matrix.CreateRotationZ(roll)
            * Matrix.CreateTranslation(preview.Position + surface.Normal * 0.005f);
        racer.Car.Draw(_device, _lit, world, preview.Distance, preview.Steering);
        _shell.Draw(_device, _lit, world, racer.Car);
    }

    public void Dispose()
    {
        foreach (var mesh in _meshes) mesh.Dispose();
        foreach (var racer in _racers) racer.Car.Dispose();
        foreach (var shell in _shells) shell.Dispose();
        _physics.Dispose();
        _lit.Dispose();
        _cutout.Dispose();
    }
}

[System.Text.Json.Serialization.JsonSerializable(typeof(float[][]), TypeInfoPropertyName = "Route")]
internal partial class RouteJsonContext : System.Text.Json.Serialization.JsonSerializerContext { }
