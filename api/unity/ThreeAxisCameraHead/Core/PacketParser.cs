using System.Collections.Generic;

namespace ThreeAxisCameraHead
{
    /// <summary>A reply packet.</summary>
    internal sealed class Reply
    {
        /// <summary>Create a reply.</summary>
        /// <param name="servoId">ID of the replying servo.</param>
        /// <param name="error">Error byte; 0 means no problem.</param>
        /// <param name="data">Returned data.</param>
        public Reply(int servoId, byte error, byte[] data)
        {
            ServoId = servoId;
            Error = error;
            Data = data;
        }

        public int ServoId { get; }

        public byte Error { get; }

        public byte[] Data { get; }
    }

    /// <summary>
    /// Splits a received byte stream into reply packets.
    /// </summary>
    internal sealed class PacketParser
    {
        // Bytes received but not yet parsed.
        private readonly List<byte> _buffer = new List<byte>();

        /// <summary>
        /// Number of frames dropped because of a wrong length or
        /// checksum.
        /// </summary>
        public int Dropped { get; private set; }

        /// <summary>
        /// Add received bytes and return the complete replies.
        /// </summary>
        /// <param name="data">Newly received bytes.</param>
        /// <returns>Valid replies found so far, in arrival order.</returns>
        public List<Reply> Feed(byte[] data)
        {
            _buffer.AddRange(data);
            var replies = new List<Reply>();
            while (DropBytesBeforeHeader() && _buffer.Count >= 4)
            {
                int length = _buffer[3];
                int total = length + 4;
                if (length >= 2 && _buffer.Count < total)
                {
                    break;
                }
                if (length < 2 || !HasValidChecksum(total))
                {
                    Dropped++;
                    _buffer.RemoveAt(0);
                    continue;
                }
                replies.Add(new Reply(
                    _buffer[2], _buffer[4],
                    _buffer.GetRange(5, total - 6).ToArray()));
                _buffer.RemoveRange(0, total);
            }
            return replies;
        }

        /// <summary>
        /// Remove the bytes before the first header. Without a header,
        /// only the last byte is kept, as it may be the first header
        /// byte.
        /// </summary>
        /// <returns>True if the buffer starts with a header.</returns>
        private bool DropBytesBeforeHeader()
        {
            for (int i = 0; i + 1 < _buffer.Count; i++)
            {
                if (_buffer[i] == Protocol.HeaderByte
                    && _buffer[i + 1] == Protocol.HeaderByte)
                {
                    _buffer.RemoveRange(0, i);
                    return true;
                }
            }
            if (_buffer.Count > 1)
            {
                _buffer.RemoveRange(0, _buffer.Count - 1);
            }
            return false;
        }

        /// <summary>
        /// Check the checksum of the frame at the start of the buffer.
        /// </summary>
        /// <param name="total">Length of the frame in bytes.</param>
        /// <returns>True if the checksum is right.</returns>
        private bool HasValidChecksum(int total)
        {
            byte[] frame = _buffer.GetRange(0, total).ToArray();
            return Protocol.Checksum(frame) == frame[total - 1];
        }
    }
}
