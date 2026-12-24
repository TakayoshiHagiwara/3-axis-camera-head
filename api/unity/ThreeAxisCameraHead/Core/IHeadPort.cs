using System;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// An open port to the servos. The tests use a simulated one.
    /// </summary>
    internal interface IHeadPort : IDisposable
    {
        /// <summary>Drop the received bytes.</summary>
        void DiscardInput();

        /// <summary>Send a packet.</summary>
        /// <param name="packet">Bytes to send.</param>
        void Write(byte[] packet);

        /// <summary>Wait a short time for received bytes.</summary>
        /// <returns>Received bytes, possibly none.</returns>
        byte[] Read();
    }
}
