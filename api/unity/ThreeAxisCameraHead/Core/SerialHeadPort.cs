// Unity has System.IO.Ports only with this setting.
#if UNITY_5_3_OR_NEWER && (NET_STANDARD || NET_STANDARD_2_1)
#error Set Player Settings > Api Compatibility Level to .NET Framework.
#endif

using System;
using System.IO.Ports;

namespace ThreeAxisCameraHead
{
    /// <summary>A serial port of the computer.</summary>
    internal sealed class SerialHeadPort : IHeadPort
    {
        // Longest wait of one Read call. The wait for a whole reply is
        // set by HeadSettings.ReplyTimeoutS.
        private const int ReadTimeoutMs = 5;

        private readonly SerialPort _port;
        private readonly byte[] _buffer = new byte[256];

        /// <summary>Open the port.</summary>
        /// <param name="portName">Name of the port.</param>
        /// <param name="baudRate">Baud rate.</param>
        public SerialHeadPort(string portName, int baudRate)
        {
            _port = new SerialPort(portName, baudRate)
            {
                ReadTimeout = ReadTimeoutMs,
            };
            _port.Open();
        }

        /// <inheritdoc/>
        public void DiscardInput()
        {
            _port.DiscardInBuffer();
        }

        /// <inheritdoc/>
        public void Write(byte[] packet)
        {
            _port.Write(packet, 0, packet.Length);
        }

        /// <inheritdoc/>
        public byte[] Read()
        {
            int count;
            try
            {
                count = _port.Read(_buffer, 0, _buffer.Length);
            }
            catch (TimeoutException)
            {
                return Array.Empty<byte>();
            }
            var data = new byte[count];
            Array.Copy(_buffer, data, count);
            return data;
        }

        /// <inheritdoc/>
        public void Dispose()
        {
            _port.Dispose();
        }
    }
}
