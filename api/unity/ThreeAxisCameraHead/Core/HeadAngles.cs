namespace ThreeAxisCameraHead
{
    /// <summary>Angles of the three axes in degrees.</summary>
    public readonly struct HeadAngles
    {
        /// <summary>Create a set of angles.</summary>
        /// <param name="yaw">Yaw angle.</param>
        /// <param name="pitch">Pitch angle.</param>
        /// <param name="roll">Roll angle.</param>
        public HeadAngles(float yaw, float pitch, float roll)
        {
            Yaw = yaw;
            Pitch = pitch;
            Roll = roll;
        }

        /// <summary>Positive to the camera's own right.</summary>
        public float Yaw { get; }

        /// <summary>Positive up.</summary>
        public float Pitch { get; }

        /// <summary>
        /// Positive clockwise, seen from the front of the camera.
        /// </summary>
        public float Roll { get; }
    }
}
