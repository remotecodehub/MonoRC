using Microsoft.Xna.Framework;

namespace MonoRC.Scenes;

internal sealed record VehicleDriveProfile(
    string Name,
    float MaxSpeedFactor,
    float ReverseSpeedFactor,
    float AccelerationMps2,
    float BrakingMps2,
    float CoastDecelerationMps2,
    float MaxSteeringRadians,
    float SteeringRateRadiansPerSecond,
    float SteeringReturnRadiansPerSecond,
    float LateralGripMps2,
    float YawAssist,
    float RearSlipSpeedThresholdMps,
    float RearSlipMaxAngleRadians,
    float RearSlipOscillationHz,
    float RearSlipDampingRatio,
    GyroSettings Gyro,
    TireSettings Tires,
    // Speed-sensitive steering: effective lock decays with speed so the
    // turn radius is a continuous function of speed (see PreviewCar).
    float SteeringSpeedReferenceMps = 1.5f,
    float SteeringSpeedSensitivity = 0.5f,
    // How fast the course (velocity-direction) turn rate itself may
    // build/decay: lateral-acceleration jerk limit, no instant jump.
    float CourseRateResponseRadiansPerSecond2 = 2.2f,
    // Direction-change (reversal) response: asymmetric rates used
    // ONLY while crossing zero against the current direction, so a
    // right->left flick answers quickly while the initial entry
    // from straight stays progressive (no lateral jump).
    float SteeringReversalRateRadiansPerSecond = 1.4f,
    float SteeringInputExponent = 1.35f,
    float CourseRateReversalResponseRadiansPerSecond2 = 4.2f,
    float RearSlipReversalRateMultiplier = 1f);

// RC drift gyro (heading-hold): reads yaw rate / rear slip angle and
// counter-steers the front wheels opposite the slip to hold heading.
internal sealed record GyroSettings(
    bool Enabled, float Gain, float MaxCorrectionRadians,
    float CorrectionRateRadiansPerSecond, float HeadingHold,
    float YawRateDamping)
{
    public static readonly GyroSettings Disabled =
        new(false, 0, 0, MathHelper.ToRadians(240), 0, 0);
}

// Drift tires: hard compound, rear lateral grip reduced so the rear
// axle breaks away; front grip kept higher for steering authority.
internal sealed record TireSettings(
    float FrontGripCoefficient, float RearGripCoefficient)
{
    public static readonly TireSettings Stock = new(1f, 1f);
}
