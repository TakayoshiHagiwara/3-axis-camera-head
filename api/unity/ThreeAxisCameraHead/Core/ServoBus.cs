using System.Diagnostics;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// Request and reply handling on a half-duplex servo bus. One
    /// instruction is sent at a time, and the next one waits for the
    /// reply, so replies never overlap.
    /// </summary>
    internal sealed class ServoBus
    {
        private readonly IHeadPort _port;
        private readonly double _replyTimeoutS;

        /// <summary>Use an open port.</summary>
        /// <param name="port">Open port.</param>
        /// <param name="replyTimeoutS">Seconds to wait for a reply.</param>
        public ServoBus(IHeadPort port, double replyTimeoutS)
        {
            _port = port;
            _replyTimeoutS = replyTimeoutS;
        }

        /// <summary>Read bytes from the memory of a servo.</summary>
        /// <param name="servoId">Target ID.</param>
        /// <param name="address">First memory address.</param>
        /// <param name="length">Number of bytes to read.</param>
        /// <returns>The bytes read.</returns>
        public byte[] Read(int servoId, byte address, byte length)
        {
            return Request(
                servoId, Protocol.ReadPacket(servoId, address, length),
                length);
        }

        /// <summary>
        /// Write bytes to the memory of a servo and wait for its reply.
        /// </summary>
        /// <param name="servoId">Target ID.</param>
        /// <param name="address">First memory address.</param>
        /// <param name="data">Bytes to write.</param>
        public void Write(int servoId, byte address, params byte[] data)
        {
            Request(servoId, Protocol.WritePacket(servoId, address, data), 0);
        }

        /// <summary>
        /// Write the same bytes to every servo at once. The servos do not
        /// reply, so a lost packet is not noticed.
        /// </summary>
        /// <param name="address">First memory address.</param>
        /// <param name="data">Bytes to write.</param>
        public void WriteAll(byte address, params byte[] data)
        {
            _port.Write(
                Protocol.WritePacket(Protocol.BroadcastId, address, data));
        }

        /// <summary>
        /// Write different bytes to several servos at once. The servos do
        /// not reply, so a lost packet is not noticed.
        /// </summary>
        /// <param name="address">
        /// First memory address, the same for all servos.
        /// </param>
        /// <param name="servoIds">Target IDs.</param>
        /// <param name="data">Bytes to write to each servo.</param>
        public void SyncWrite(byte address, int[] servoIds, byte[][] data)
        {
            _port.Write(Protocol.SyncWritePacket(address, servoIds, data));
        }

        /// <summary>
        /// Send a packet and wait for the matching reply. Bytes left over
        /// from an earlier request are dropped first.
        /// </summary>
        /// <param name="servoId">Target ID.</param>
        /// <param name="packet">Instruction packet.</param>
        /// <param name="length">
        /// Number of data bytes in the expected reply.
        /// </param>
        /// <returns>Data of the reply.</returns>
        private byte[] Request(int servoId, byte[] packet, int length)
        {
            _port.DiscardInput();
            _port.Write(packet);
            var parser = new PacketParser();
            var clock = Stopwatch.StartNew();
            while (clock.Elapsed.TotalSeconds < _replyTimeoutS)
            {
                foreach (Reply reply in parser.Feed(_port.Read()))
                {
                    if (reply.ServoId != servoId)
                    {
                        continue;
                    }
                    if (reply.Error != 0)
                    {
                        throw new ServoException(servoId, reply.Error);
                    }
                    if (reply.Data.Length == length)
                    {
                        return reply.Data;
                    }
                }
            }
            throw new NoReplyException(servoId);
        }
    }
}
