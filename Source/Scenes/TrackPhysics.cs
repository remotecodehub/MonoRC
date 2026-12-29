using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using Microsoft.Xna.Framework;

namespace MonoRC.Scenes;

/// <summary>Triangle sampled heightfield and spatially indexed static mesh collision.</summary>
internal sealed class TrackPhysics : IDisposable
{
    private const float CellSize = 0.5f;
    // Fallback capsule size from surfaces.json, used only if a car
    // manifest has no collision block (RcCar derives its own then).
    private float _carRadius = 0.17f;
    private float _carHeight = 0.095f;
    public CarCollisionShape FallbackShape =>
        new(_carRadius, 0, _carHeight, 0, 0, 0.25f);
    private float _sweepStep = 0.0068f;
    public float GravityMps2 { get; private set; } = 9.81f;
    private readonly Dictionary<long, List<Triangle>> _surfaces = new();
    private readonly Dictionary<long, List<Triangle>> _obstacles = new();
    private readonly Dictionary<TrackSurfaceKind, float> _grip;

    private readonly record struct Triangle(Vector3 A, Vector3 B, Vector3 C, TrackSurfaceKind Kind)
    {
        public float MinX => MathF.Min(A.X, MathF.Min(B.X, C.X));
        public float MaxX => MathF.Max(A.X, MathF.Max(B.X, C.X));
        public float MinZ => MathF.Min(A.Z, MathF.Min(B.Z, C.Z));
        public float MaxZ => MathF.Max(A.Z, MathF.Max(B.Z, C.Z));
        public float MinY => MathF.Min(A.Y, MathF.Min(B.Y, C.Y));
        public float MaxY => MathF.Max(A.Y, MathF.Max(B.Y, C.Y));
    }

    public TrackPhysics()
    {
        string root = "Tracks/drift-race-track/Runtime/";
        _grip = new Dictionary<TrackSurfaceKind, float>
        {
            [TrackSurfaceKind.Asphalt] = 1f,
            [TrackSurfaceKind.Dirt] = 0.58f,
            [TrackSurfaceKind.Grass] = 0.42f
        };
        using (var stream = TitleContainer.OpenStream("Content/" + root + "surfaces.json"))
        using (var doc = JsonDocument.Parse(stream))
        {
            var data = doc.RootElement;
            ReadGrip(data, "asphalt", TrackSurfaceKind.Asphalt);
            ReadGrip(data, "dirt", TrackSurfaceKind.Dirt);
            ReadGrip(data, "grass", TrackSurfaceKind.Grass);
            if (data.TryGetProperty("gravityMps2", out var gravity)) GravityMps2 = gravity.GetSingle();
            if (data.TryGetProperty("carRadiusM", out var radius)) _carRadius = radius.GetSingle();
            if (data.TryGetProperty("carHeightM", out var height)) _carHeight = height.GetSingle();
            if (data.TryGetProperty("collisionSweepStepM", out var sweep)) _sweepStep = Math.Clamp(sweep.GetSingle(), 0.002f, 0.025f);
        }
        Load(root + "asphalt.mesh", TrackSurfaceKind.Asphalt, _surfaces);
        Load(root + "dirt.mesh", TrackSurfaceKind.Dirt, _surfaces);
        Load(root + "grass.mesh", TrackSurfaceKind.Grass, _surfaces);
        Load(root + "collision.mesh", TrackSurfaceKind.Grass, _obstacles);
    }

    private void ReadGrip(JsonElement data, string name, TrackSurfaceKind kind)
    {
        if (data.TryGetProperty(name, out var value))
        {
            float grip = value.GetSingle();
            if (grip is > 0 and <= 2) _grip[kind] = grip;
        }
    }

    private static long Key(int x, int z) => ((long)x << 32) | (uint)z;
    private static int Cell(float value) => (int)MathF.Floor(value / CellSize);

    private static void Add(Dictionary<long, List<Triangle>> cells, Triangle triangle, float expand = 0)
    {
        int minX = Cell(triangle.MinX - expand), maxX = Cell(triangle.MaxX + expand);
        int minZ = Cell(triangle.MinZ - expand), maxZ = Cell(triangle.MaxZ + expand);
        // Reject malformed geometry that would allocate an unreasonable bucket footprint.
        long bucketCount = (long)(maxX - minX + 1) * (maxZ - minZ + 1);
        if (bucketCount > 250000) return;
        for (int x = minX; x <= maxX; x++)
        for (int z = minZ; z <= maxZ; z++)
        {
            long key = Key(x, z);
            if (!cells.TryGetValue(key, out var list)) cells[key] = list = new List<Triangle>();
            list.Add(triangle);
        }
    }

    private static void Load(string path, TrackSurfaceKind kind, Dictionary<long, List<Triangle>> cells)
    {
        using var stream = TitleContainer.OpenStream("Content/" + path);
        using var reader = new BinaryReader(stream);
        if (reader.ReadUInt32() != 0x3143524d) throw new InvalidDataException("Invalid track mesh " + path);
        int vertices = checked((int)reader.ReadUInt32());
        int indices = checked((int)reader.ReadUInt32());
        var positions = new Vector3[vertices];
        for (int i = 0; i < vertices; i++)
        {
            positions[i] = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
            for (int j = 0; j < 5; j++) _ = reader.ReadSingle();
        }
        for (int i = 0; i < indices; i += 3)
        {
            var a = positions[checked((int)reader.ReadUInt32())];
            var b = positions[checked((int)reader.ReadUInt32())];
            var c = positions[checked((int)reader.ReadUInt32())];
            Add(cells, new Triangle(a, b, c, kind));
        }
    }

    public TrackSurfaceSample Sample(Vector3 position)
    {
        int cx = Cell(position.X), cz = Cell(position.Z);
        TrackSurfaceSample? ground = null;
        // Asphalt wins overlaps with the terrain underlay; dirt stays a separate tagged material.
        for (int ring = 0; ring <= 1; ring++)
        for (int x = cx - ring; x <= cx + ring; x++)
        for (int z = cz - ring; z <= cz + ring; z++)
        {
            if (ring == 1 && x != cx - 1 && x != cx + 1 && z != cz - 1 && z != cz + 1) continue;
            if (!_surfaces.TryGetValue(Key(x, z), out var triangles)) continue;
            foreach (var t in triangles)
            {
                if (position.X < t.MinX - 0.001f || position.X > t.MaxX + 0.001f ||
                    position.Z < t.MinZ - 0.001f || position.Z > t.MaxZ + 0.001f) continue;
                if (!HeightAt(t, position.X, position.Z, out float height, out var normal)) continue;
                var sample = new TrackSurfaceSample(t.Kind, height, normal, _grip[t.Kind]);
                if (ground is null || (sample.Kind == TrackSurfaceKind.Asphalt && ground.Value.Kind != TrackSurfaceKind.Asphalt) ||
                    (sample.Kind == ground.Value.Kind && sample.Height > ground.Value.Height)) ground = sample;
            }
        }
        return ground ?? TrackSurfaceSample.Fallback;
    }

    private static bool HeightAt(Triangle t, float x, float z, out float y, out Vector3 normal)
    {
        var v0 = new Vector2(t.B.X - t.A.X, t.B.Z - t.A.Z);
        var v1 = new Vector2(t.C.X - t.A.X, t.C.Z - t.A.Z);
        var v2 = new Vector2(x - t.A.X, z - t.A.Z);
        float den = v0.X * v1.Y - v1.X * v0.Y;
        if (MathF.Abs(den) < 1e-8f) { y = 0; normal = Vector3.Up; return false; }
        float b = (v2.X * v1.Y - v1.X * v2.Y) / den;
        float c = (v0.X * v2.Y - v2.X * v0.Y) / den;
        float a = 1 - b - c;
        if (a < -0.001f || b < -0.001f || c < -0.001f) { y = 0; normal = Vector3.Up; return false; }
        y = a * t.A.Y + b * t.B.Y + c * t.C.Y;
        normal = Vector3.Cross(t.B - t.A, t.C - t.A);
        if (normal.Y < 0) normal = -normal;
        normal = normal.LengthSquared() > 1e-8f ? Vector3.Normalize(normal) : Vector3.Up;
        return true;
    }

    /// <summary>
    /// Swept capsule move against the track obstacle mesh (barriers,
    /// posts). The capsule is tested as circles at its segment ends
    /// plus its centre, using the car's own collision shape. On a hit
    /// the car is pushed out along the contact normal and the
    /// remaining motion slides along the barrier instead of stopping.
    /// </summary>
    public bool MoveCapsule(Vector3 from, Vector3 to, Vector3 forward,
        CarCollisionShape shape, out Vector3 resolved, out Vector3 normal)
    {
        var delta = to - from;
        int steps = Math.Max(1, (int)MathF.Ceiling(delta.Length() / _sweepStep));
        resolved = from;
        normal = Vector3.Zero;
        for (int step = 1; step <= steps; step++)
        {
            var candidate = Vector3.Lerp(from, to, (float)step / steps);
            candidate.Y = Sample(candidate).Height;
            if (OverlapsCapsule(candidate, forward, shape,
                    out normal, out float penetration))
            {
                if (Vector3.Dot(normal, delta) > 0) normal = -normal;
                var pushed = candidate + normal * (penetration + 0.002f);
                // Slide: keep the tangential part of the remaining
                // motion if that pose is free.
                var remaining = to - candidate;
                var slide = remaining - normal * Vector3.Dot(remaining, normal);
                var slid = pushed + slide;
                slid.Y = Sample(slid).Height;
                resolved = OverlapsCapsule(slid, forward, shape, out _, out _)
                    ? pushed : slid;
                resolved.Y = Sample(resolved).Height;
                return true;
            }
            resolved = candidate;
        }
        return false;
    }

    /// <summary>
    /// Positional track correction for a car that is not sweeping
    /// (automatic route pose): if its capsule overlaps an obstacle,
    /// return the pushed-out position and contact normal.
    /// </summary>
    public bool ResolveObstacle(Vector3 position, Vector3 forward,
        CarCollisionShape shape, out Vector3 corrected, out Vector3 normal)
    {
        corrected = position;
        if (!OverlapsCapsule(position, forward, shape,
                out normal, out float penetration))
            return false;
        corrected = position + normal * (penetration + 0.002f);
        corrected.Y = Sample(corrected).Height;
        return true;
    }

    private bool OverlapsCapsule(Vector3 position, Vector3 forward,
        CarCollisionShape shape, out Vector3 push, out float penetration)
    {
        var (rear, front) = shape.Segment(position, forward);
        push = Vector3.Zero;
        penetration = 0;
        foreach (var center in new[] { rear, shape.Center(position, forward), front })
        {
            var probe = new Vector3(center.X, position.Y, center.Z);
            if (OverlapsObstacle(probe, shape.Radius, shape.Height,
                    out var candidatePush, out float candidatePenetration)
                && candidatePenetration > penetration)
            {
                push = candidatePush;
                penetration = candidatePenetration;
            }
        }
        return penetration > 0;
    }

    private bool OverlapsObstacle(Vector3 center, float radius, float height,
        out Vector3 push, out float penetration)
    {
        int cx = Cell(center.X), cz = Cell(center.Z);
        push = Vector3.Zero;
        float deepest = 0;
        for (int x = cx - 1; x <= cx + 1; x++)
        for (int z = cz - 1; z <= cz + 1; z++)
        {
            if (!_obstacles.TryGetValue(Key(x, z), out var triangles)) continue;
            foreach (var t in triangles)
            {
                if (center.Y + height < t.MinY - 0.015f || center.Y - 0.01f > t.MaxY + 0.015f) continue;
                if (center.X < t.MinX - radius || center.X > t.MaxX + radius ||
                    center.Z < t.MinZ - radius || center.Z > t.MaxZ + radius) continue;
                var q = ClosestPoint2D(center, t);
                var away = new Vector2(center.X - q.X, center.Z - q.Y);
                float distance = away.Length();
                float overlap = radius - distance;
                if (overlap <= deepest) continue;
                if (distance > 1e-5f) away /= distance;
                else
                {
                    var edge = new Vector2(t.B.X - t.A.X, t.B.Z - t.A.Z);
                    away = edge.LengthSquared() > 1e-8f ? Vector2.Normalize(new Vector2(-edge.Y, edge.X)) : Vector2.UnitX;
                }
                push = new Vector3(away.X, 0, away.Y);
                deepest = overlap;
            }
        }
        penetration = deepest;
        return deepest > 0;
    }

    private static Vector2 ClosestPoint2D(Vector3 p, Triangle t)
    {
        var a = new Vector2(t.A.X, t.A.Z); var b = new Vector2(t.B.X, t.B.Z); var c = new Vector2(t.C.X, t.C.Z);
        var v0 = b - a; var v1 = c - a; var v2 = new Vector2(p.X, p.Z) - a;
        float den = v0.X * v1.Y - v1.X * v0.Y;
        if (MathF.Abs(den) > 1e-8f)
        {
            float u = (v2.X * v1.Y - v1.X * v2.Y) / den;
            float v = (v0.X * v2.Y - v2.X * v0.Y) / den;
            if (u >= 0 && v >= 0 && u + v <= 1) return new Vector2(p.X, p.Z);
        }
        var ab = ClosestSegment(new Vector2(p.X,p.Z), a,b);
        var bc = ClosestSegment(new Vector2(p.X,p.Z), b,c);
        var ca = ClosestSegment(new Vector2(p.X,p.Z), c,a);
        float dab = Vector2.DistanceSquared(new Vector2(p.X,p.Z),ab);
        float dbc = Vector2.DistanceSquared(new Vector2(p.X,p.Z),bc);
        float dca = Vector2.DistanceSquared(new Vector2(p.X,p.Z),ca);
        return dab <= dbc && dab <= dca ? ab : dbc <= dca ? bc : ca;
    }

    private static Vector2 ClosestSegment(Vector2 p, Vector2 a, Vector2 b)
    {
        var ab = b - a;
        float t = ab.LengthSquared() > 1e-8f ? Math.Clamp(Vector2.Dot(p - a, ab) / ab.LengthSquared(), 0, 1) : 0;
        return a + ab * t;
    }

    public void Dispose() { _surfaces.Clear(); _obstacles.Clear(); }
}
