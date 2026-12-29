using System;
using System.IO;
using System.Text.Json;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Content;
using Microsoft.Xna.Framework.Graphics;

namespace MonoRC.Scenes;

// Manifest-driven RC car: loads any Runtime/manifest.json (schema v2)
// renderParts, so TT02, FlyingFish (with internal parts) and future
// cars share one reader.
internal sealed class RcCar : IDisposable
{
    private readonly string _root;
    public string Name { get; }
    private readonly StaticMesh[] _meshes;
    private readonly Vector3[] _pivots;
    private readonly bool[] _spin;
    private readonly bool[] _steer;
    private readonly Texture2D _texture;

    public float WheelRadius { get; }
    public float Wheelbase { get; }
    // Outer track width (wheel pivot span + tire width), derived from
    // the manifest renderParts/dimensions. Used to fit body shells.
    public float TrackOuterWidth { get; private set; }
    private float _trackPivotSpan;
    public float NoLoadSpeedMps { get; }
    public float NoLoadSpeedKph => NoLoadSpeedMps * 3.6f;
    public float RootYawOffset { get; }
    public VehicleDriveProfile Onroad { get; }
    public VehicleDriveProfile Drift { get; }
    public VehicleDriveProfile DefaultProfile { get; }
    public CarCollisionShape Collision { get; }

    public RcCar(GraphicsDevice device, ContentManager content, string root, string name)
    {
        _root = root;
        Name = name;
        using var stream = TitleContainer.OpenStream("Content/" + _root + "manifest.json");
        using var document = JsonDocument.Parse(stream);
        var manifest = document.RootElement;
        WheelRadius = manifest.GetProperty("wheelRadius").GetSingle();
        Wheelbase = manifest.GetProperty("wheelbaseM").GetSingle();
        var orientation = manifest.GetProperty("orientation");
        RootYawOffset = MathHelper.ToRadians(
            orientation.GetProperty("vehicleRootYawOffsetDegrees").GetSingle());
        NoLoadSpeedMps = manifest.GetProperty("powertrain")
            .GetProperty("speedCalculation").GetProperty("theoreticalNoLoadMps").GetSingle();
        if (WheelRadius <= 0 || Wheelbase <= 0 || NoLoadSpeedMps <= 0)
            throw new InvalidDataException(Name + " dimensions or powertrain speed are invalid");

        var profiles = manifest.GetProperty("profiles");
        Onroad = ReadProfile(profiles.GetProperty("onroad"));
        Drift = ReadProfile(profiles.GetProperty("drift"));
        string defaultName = profiles.GetProperty("default").GetString() ?? "onroad";
        DefaultProfile = string.Equals(defaultName, "drift", StringComparison.OrdinalIgnoreCase)
            ? Drift : Onroad;

        Collision = ReadCollision(manifest, Wheelbase, WheelRadius);

        var renderParts = manifest.GetProperty("renderParts");
        _meshes = new StaticMesh[renderParts.GetArrayLength()];
        _pivots = new Vector3[_meshes.Length];
        _spin = new bool[_meshes.Length];
        _steer = new bool[_meshes.Length];
        int i = 0;
        foreach (var part in renderParts.EnumerateArray())
        {
            string mesh = part.GetProperty("mesh").GetString()
                ?? throw new InvalidDataException(Name + " render part has no mesh filename");
            _meshes[i] = new StaticMesh(device, _root + mesh);
            _pivots[i] = ReadVector3(part.GetProperty("pivot"));
            _spin[i] = part.GetProperty("spin").GetBoolean();
            _steer[i] = part.GetProperty("steer").GetBoolean();
            i++;
        }
        float tireWidth = manifest.TryGetProperty("dimensions", out var dims)
            && dims.TryGetProperty("tireWidthM", out var tw)
            ? tw.GetSingle() : WheelRadius * 0.8f;
        float pivotSpan = 0;
        for (int j = 0; j < _meshes.Length; j++)
            if (_spin[j])
                pivotSpan = Math.Max(pivotSpan, Math.Abs(_pivots[j].X) * 2);
        _trackPivotSpan = pivotSpan;
        TrackOuterWidth = pivotSpan + tireWidth;
        _texture = content.Load<Texture2D>(_root + "car");
    }

    // Optional schema-v2 "collision" block (add_collisions.py). Older
    // manifests without it fall back to a capsule derived from the
    // wheelbase/wheel radius, so every car collides either way.
    private static CarCollisionShape ReadCollision(
        JsonElement manifest, float wheelbase, float wheelRadius)
    {
        if (!manifest.TryGetProperty("collision", out var collision)
            || collision.ValueKind != JsonValueKind.Object)
            return CarCollisionShape.Fallback(wheelbase, wheelRadius);
        float radius = collision.GetProperty("radiusM").GetSingle();
        float segmentHalf = collision.GetProperty("segmentHalfLengthM").GetSingle();
        float height = collision.GetProperty("heightM").GetSingle();
        var center = ReadVector3(collision.GetProperty("centerOffsetM"));
        float restitution = collision.TryGetProperty("restitution", out var r)
            ? Math.Clamp(r.GetSingle(), 0, 1) : 0.25f;
        if (radius <= 0 || segmentHalf < 0 || height <= 0)
            return CarCollisionShape.Fallback(wheelbase, wheelRadius);
        // Game-local centre is [x, up, z] with the nose at -Z, so the
        // forward offset is -center.Z.
        return new CarCollisionShape(radius, segmentHalf, height,
            -center.Z, center.X, restitution);
    }

    private static VehicleDriveProfile ReadProfile(JsonElement profile) => new(
        profile.GetProperty("name").GetString() ?? "Onroad",
        profile.GetProperty("maxSpeedFactor").GetSingle(),
        profile.GetProperty("reverseSpeedFactor").GetSingle(),
        profile.GetProperty("accelerationMps2").GetSingle(),
        profile.GetProperty("brakingMps2").GetSingle(),
        profile.GetProperty("coastDecelerationMps2").GetSingle(),
        MathHelper.ToRadians(profile.GetProperty("maxSteeringDegrees").GetSingle()),
        MathHelper.ToRadians(profile.GetProperty("steeringRateDegreesPerSecond").GetSingle()),
        MathHelper.ToRadians(profile.GetProperty("steeringReturnDegreesPerSecond").GetSingle()),
        profile.GetProperty("lateralGripMps2").GetSingle(),
        profile.GetProperty("yawAssist").GetSingle(),
        profile.GetProperty("rearSlipSpeedThresholdMps").GetSingle(),
        MathHelper.ToRadians(profile.GetProperty("rearSlipMaxAngleDegrees").GetSingle()),
        profile.GetProperty("rearSlipOscillationHz").GetSingle(),
        profile.GetProperty("rearSlipDampingRatio").GetSingle(),
        ReadGyro(profile), ReadTires(profile),
        ReadOptional(profile, "steeringSpeedReferenceMps", 1.5f, 0.2f, 10f),
        ReadOptional(profile, "steeringSpeedSensitivity", 0.5f, 0f, 3f),
        MathHelper.ToRadians(ReadOptional(profile,
            "courseRateResponseDegreesPerSecond2", 126f, 10f, 720f)),
        MathHelper.ToRadians(ReadOptional(profile,
            "steeringReversalRateDegreesPerSecond", 80f, 1f, 720f)),
        ReadOptional(profile, "steeringInputExponent", 1.35f, 0.5f, 3f),
        MathHelper.ToRadians(ReadOptional(profile,
            "courseRateReversalResponseDegreesPerSecond2", 240f, 10f, 1440f)),
        ReadOptional(profile, "rearSlipReversalRateMultiplier", 1f, 1f, 5f));

    // Optional schema-v2 steering-dynamics fields; older manifests
    // without them keep the defaults above.
    private static float ReadOptional(JsonElement profile, string name,
        float fallback, float low, float high) =>
        profile.TryGetProperty(name, out var value)
            ? Math.Clamp(value.GetSingle(), low, high) : fallback;

    // Optional schema-v2 drift setup: gyro + drift tires. Older
    // manifests without them default to gyro off / grip 1.0.
    private static GyroSettings ReadGyro(JsonElement profile)
    {
        if (!profile.TryGetProperty("gyro", out var gyro)
            || gyro.ValueKind != JsonValueKind.Object)
            return GyroSettings.Disabled;
        float Get(string name, float fallback) =>
            gyro.TryGetProperty(name, out var v) ? v.GetSingle() : fallback;
        return new GyroSettings(
            gyro.TryGetProperty("enabled", out var e) && e.GetBoolean(),
            Math.Clamp(Get("gain", 0), 0, 2),
            MathHelper.ToRadians(Math.Clamp(Get("maxCorrectionDegrees", 0), 0, 45)),
            MathHelper.ToRadians(Math.Clamp(
                Get("correctionRateDegreesPerSecond", 240), 0, 720)),
            Math.Clamp(Get("headingHold", 0), 0, 1),
            Math.Clamp(Get("yawRateDamping", 0), 0, 2));
    }

    private static TireSettings ReadTires(JsonElement profile)
    {
        if (!profile.TryGetProperty("tires", out var tires)
            || tires.ValueKind != JsonValueKind.Object)
            return TireSettings.Stock;
        float Get(string name) => tires.TryGetProperty(name, out var v)
            ? Math.Clamp(v.GetSingle(), 0.05f, 1.5f) : 1f;
        return new TireSettings(Get("frontGripCoefficient"),
            Get("rearGripCoefficient"));
    }

    private static Vector3 ReadVector3(JsonElement values)
    {
        if (values.GetArrayLength() != 3)
            throw new InvalidDataException("Render part pivot must contain three values");
        return new Vector3(values[0].GetSingle(), values[1].GetSingle(), values[2].GetSingle());
    }

    public void Draw(GraphicsDevice device, BasicEffect effect, Matrix world, float distance, float steering)
    {
        effect.Texture = _texture;
        effect.DiffuseColor = Vector3.One;
        for (int i = 0; i < _meshes.Length; i++)
        {
            // Positive local X roll carries the tire bottom toward source +Y; the
            // configured 180-degree root yaw maps it to game +Z.
            effect.World = RcWheelPose.Create(_spin[i], _steer[i], distance, WheelRadius,
                steering, _pivots[i], Wheelbase, _trackPivotSpan) * world;
            foreach (var pass in effect.CurrentTechnique.Passes)
            {
                pass.Apply();
                _meshes[i].Draw(device);
            }
        }
    }

    public void Dispose()
    {
        foreach (var mesh in _meshes) mesh.Dispose();
    }
}
