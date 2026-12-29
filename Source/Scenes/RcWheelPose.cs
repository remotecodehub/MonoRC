using System;
using Microsoft.Xna.Framework;

namespace MonoRC.Scenes;

internal static class RcWheelPose
{
    // Visual steering angle for one front wheel. PreviewCar.Steering
    // is the bicycle-model angle at the axle centre; a real RC front
    // axle follows Ackermann geometry, so the inner wheel (toward
    // the turn) steers more than the outer one. Local pivot X < 0 is
    // the car's left and positive steering turns left, hence the
    // inner wheel is the one whose pivot sign opposes the steering
    // sign. Without wheelbase/track data the centre angle is used.
    public static float WheelSteeringAngle(float steering, Vector3 pivot,
        float wheelbase, float track)
    {
        if (steering == 0 || wheelbase <= 0 || track <= 0)
            return steering;
        float sign = MathF.Sign(steering);
        float radius = wheelbase / MathF.Tan(MathF.Abs(steering));
        bool inner = pivot.X * sign < 0;
        float denominator = radius + (inner ? -track * 0.5f : track * 0.5f);
        return sign * MathF.Atan(wheelbase
            / MathF.Max(denominator, wheelbase * 0.2f));
    }

    // The mesh is centered on local X. Positive X roll toward source +Y becomes game +Z after root yaw.
    // Steering rotates about local Y (up) at the wheel pivot, after
    // spin, so the tire plane visibly yaws with the effective angle
    // (driver input plus gyro counter-steer in drift).
    public static Matrix Create(bool spin, bool steer, float distance, float radius,
        float steering, Vector3 pivot, float wheelbase = 0, float track = 0) =>
        (spin ? Matrix.CreateRotationX(distance / radius) : Matrix.Identity)
        * (steer
            ? Matrix.CreateRotationY(
                WheelSteeringAngle(steering, pivot, wheelbase, track))
            : Matrix.Identity)
        * Matrix.CreateTranslation(pivot);
}
