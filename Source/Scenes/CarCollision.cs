using System;
using Microsoft.Xna.Framework;

namespace MonoRC.Scenes;

// Ground-plane capsule for one car, from the manifest "collision"
// block written by add_collisions.py (measured render-mesh bounds).
// The segment runs along the car's forward axis; Radius is the
// measured half width. CenterForwardOffset shifts the segment centre
// toward the nose (bumpers make the bounds centre sit ahead of the
// axle midpoint).
internal readonly record struct CarCollisionShape(
    float Radius,
    float SegmentHalfLength,
    float Height,
    float CenterForwardOffset,
    float CenterSideOffset,
    float Restitution)
{
    public static CarCollisionShape Fallback(float wheelbase, float wheelRadius)
    {
        float radius = wheelbase * 0.36f;
        float halfLength = wheelbase / 2f + wheelRadius * 1.15f;
        return new CarCollisionShape(radius, MathF.Max(0, halfLength - radius),
            wheelRadius * 2.6f, 0, 0, 0.25f);
    }

    public Vector3 Center(Vector3 position, Vector3 forward)
    {
        var right = Vector3.Normalize(Vector3.Cross(Vector3.Up, forward));
        return position + forward * CenterForwardOffset + right * CenterSideOffset;
    }

    public (Vector3 Rear, Vector3 Front) Segment(Vector3 position, Vector3 forward)
    {
        var center = Center(position, forward);
        return (center - forward * SegmentHalfLength,
                center + forward * SegmentHalfLength);
    }
}

internal static class CarCollision
{
    // Capsule-vs-capsule in the XZ plane. On overlap, normal points
    // from car A to car B and penetration is the overlap depth.
    public static bool CapsuleOverlap(
        Vector3 positionA, Vector3 forwardA, CarCollisionShape shapeA,
        Vector3 positionB, Vector3 forwardB, CarCollisionShape shapeB,
        out Vector3 normal, out float penetration)
    {
        var (a0, a1) = shapeA.Segment(positionA, forwardA);
        var (b0, b1) = shapeB.Segment(positionB, forwardB);
        var closestA = ClosestPointOnSegment(a0, a1, b0, b1, out var closestB);
        var delta = new Vector3(closestB.X - closestA.X, 0, closestB.Z - closestA.Z);
        float distance = delta.Length();
        float radii = shapeA.Radius + shapeB.Radius;
        penetration = radii - distance;
        if (penetration <= 0)
        {
            normal = Vector3.Zero;
            return false;
        }
        if (distance > 1e-5f)
        {
            normal = delta / distance;
        }
        else
        {
            // Concentric capsules: separate sideways from A.
            normal = Vector3.Normalize(Vector3.Cross(Vector3.Up, forwardA));
            penetration = radii;
        }
        return true;
    }

    // Closest points between two segments, projected to XZ.
    private static Vector3 ClosestPointOnSegment(
        Vector3 p1, Vector3 q1, Vector3 p2, Vector3 q2, out Vector3 closest2)
    {
        var d1 = new Vector2(q1.X - p1.X, q1.Z - p1.Z);
        var d2 = new Vector2(q2.X - p2.X, q2.Z - p2.Z);
        var r = new Vector2(p1.X - p2.X, p1.Z - p2.Z);
        float a = Vector2.Dot(d1, d1), e = Vector2.Dot(d2, d2);
        float f = Vector2.Dot(d2, r);
        float s, t;
        if (a <= 1e-8f && e <= 1e-8f)
        {
            s = t = 0;
        }
        else if (a <= 1e-8f)
        {
            s = 0;
            t = Math.Clamp(f / e, 0, 1);
        }
        else
        {
            float c = Vector2.Dot(d1, r);
            if (e <= 1e-8f)
            {
                t = 0;
                s = Math.Clamp(-c / a, 0, 1);
            }
            else
            {
                float b = Vector2.Dot(d1, d2);
                float denominator = a * e - b * b;
                s = denominator > 1e-8f
                    ? Math.Clamp((b * f - c * e) / denominator, 0, 1) : 0;
                t = (b * s + f) / e;
                if (t < 0)
                {
                    t = 0;
                    s = Math.Clamp(-c / a, 0, 1);
                }
                else if (t > 1)
                {
                    t = 1;
                    s = Math.Clamp((b - c) / a, 0, 1);
                }
            }
        }
        closest2 = new Vector3(p2.X + d2.X * t, 0, p2.Z + d2.Y * t);
        return new Vector3(p1.X + d1.X * s, 0, p1.Z + d1.Y * s);
    }
}
