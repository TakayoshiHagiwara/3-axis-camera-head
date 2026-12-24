using System;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// Settings of the camera head. They are checked and copied when a
    /// <see cref="CameraHead"/> is created; later changes have no effect.
    /// </summary>
    public sealed class HeadSettings
    {
        // Largest angle that a range may contain, in degrees.
        private const float RangeLimit = 179;

        /// <summary>Baud rate of the servos.</summary>
        public int BaudRate { get; set; } = 115200;

        /// <summary>ID of the yaw servo.</summary>
        public int YawId { get; set; } = 1;

        /// <summary>ID of the pitch servo.</summary>
        public int PitchId { get; set; } = 2;

        /// <summary>ID of the roll servo.</summary>
        public int RollId { get; set; } = 3;

        /// <summary>
        /// Smallest and largest yaw angle in degrees. Must include 0.
        /// </summary>
        public (float Min, float Max) YawRange { get; set; } = (-30, 30);

        /// <summary>
        /// Smallest and largest pitch angle in degrees. Must include 0.
        /// </summary>
        public (float Min, float Max) PitchRange { get; set; } = (-30, 30);

        /// <summary>
        /// Smallest and largest roll angle in degrees. Must include 0.
        /// </summary>
        public (float Min, float Max) RollRange { get; set; } = (-30, 30);

        /// <summary>
        /// Torque limit in 0.1 % units, from 1 to 1000.
        /// </summary>
        public int TorqueLimit { get; set; } = 300;

        /// <summary>
        /// Acceleration in 100 steps/s^2 units, from 1 to 254.
        /// </summary>
        public int Acceleration { get; set; } = 254;

        /// <summary>
        /// Highest speed for <see cref="CameraHead.SetAngles"/> in
        /// steps/s. 1000 steps/s are about 88 degrees/s.
        /// </summary>
        public int Speed { get; set; } = 3000;

        /// <summary>
        /// Highest speed for <see cref="CameraHead.Home"/> in steps/s.
        /// </summary>
        public int HomeSpeed { get; set; } = 500;

        /// <summary>
        /// Longest time <see cref="CameraHead.Home"/> may take, in
        /// seconds.
        /// </summary>
        public double HomeTimeoutS { get; set; } = 5;

        /// <summary>
        /// Seconds to wait for the reply of one servo.
        /// </summary>
        public double ReplyTimeoutS { get; set; } = 0.05;

        /// <summary>
        /// Check the values that are sent to the servos and copy the
        /// settings.
        /// </summary>
        /// <returns>Copy that later changes do not reach.</returns>
        internal HeadSettings CheckedCopy()
        {
            CheckRange(nameof(YawRange), YawRange);
            CheckRange(nameof(PitchRange), PitchRange);
            CheckRange(nameof(RollRange), RollRange);
            CheckValue(nameof(TorqueLimit), TorqueLimit, 1000);
            CheckValue(nameof(Acceleration), Acceleration, 254);
            CheckValue(nameof(Speed), Speed, Protocol.SpeedMax);
            CheckValue(nameof(HomeSpeed), HomeSpeed, Protocol.SpeedMax);
            return (HeadSettings)MemberwiseClone();
        }

        /// <summary>
        /// Throw an exception if a range is not usable.
        /// </summary>
        /// <param name="name">Name of the setting.</param>
        /// <param name="range">Range in degrees.</param>
        private static void CheckRange(
            string name, (float Min, float Max) range)
        {
            bool valid = range.Min >= -RangeLimit && range.Min <= 0
                && range.Max >= 0 && range.Max <= RangeLimit;
            if (!valid)
            {
                throw new ArgumentException(
                    $"{name} must include 0 and stay within "
                    + $"{-RangeLimit} to {RangeLimit}.");
            }
        }

        /// <summary>
        /// Throw an exception if a value is outside its limits.
        /// </summary>
        /// <param name="name">Name of the setting.</param>
        /// <param name="value">Value to check.</param>
        /// <param name="largest">Largest allowed value.</param>
        private static void CheckValue(string name, int value, int largest)
        {
            if (value < 1 || value > largest)
            {
                throw new ArgumentException(
                    $"{name} must be 1 to {largest}.");
            }
        }
    }
}
