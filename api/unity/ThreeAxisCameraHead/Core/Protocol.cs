using System;
using System.Collections.Generic;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// Packet format of FF FF protocol serial bus servos.
    /// </summary>
    /// <remarks>
    /// An instruction packet is <c>FF FF ID LEN INST PARAM... CHK</c>
    /// where LEN is the number of parameters plus two and CHK is the
    /// inverted low byte of the sum from ID to the last parameter. A
    /// reply packet has the same layout with an error byte in place of
    /// INST. Two-byte values are sent low byte first. This class only
    /// builds and checks bytes. It does not open a port.
    /// </remarks>
    internal static class Protocol
    {
        public const byte HeaderByte = 0xFF;
        public const int BroadcastId = 0xFE;

        public const byte InstructionRead = 0x02;
        public const byte InstructionWrite = 0x03;
        public const byte InstructionSyncWrite = 0x83;

        // Memory addresses. The goal position is followed by the goal
        // time and the goal speed, so the three can be written together.
        public const byte AddressTorqueEnable = 40;
        public const byte AddressAcceleration = 41;
        public const byte AddressGoalPosition = 42;
        public const byte AddressTorqueLimit = 48;
        public const byte AddressPresentPosition = 56;

        public const int PositionMax = 4095;
        public const int SpeedMax = 0x7FFF;

        // Names of the bits of the error byte in a reply, from bit 0.
        private static readonly string[] ErrorNames =
        {
            "input voltage", "angle sensor", "temperature", "current",
            "angle limit", "overload",
        };

        /// <summary>Return the checksum of a packet.</summary>
        /// <param name="packet">
        /// Complete packet; its last byte is not used.
        /// </param>
        /// <returns>Inverted low byte of the sum.</returns>
        public static byte Checksum(byte[] packet)
        {
            int sum = 0;
            for (int i = 2; i < packet.Length - 1; i++)
            {
                sum += packet[i];
            }
            return (byte)(~sum & 0xFF);
        }

        /// <summary>
        /// Convert a value to two bytes, low byte first.
        /// </summary>
        /// <param name="value">Value from 0 to 65535.</param>
        /// <returns>Two bytes.</returns>
        public static byte[] EncodeWord(int value)
        {
            CheckRange(nameof(value), value, 0, 0xFFFF);
            return new[] { (byte)(value & 0xFF), (byte)(value >> 8) };
        }

        /// <summary>
        /// Convert two bytes, low byte first, to a value.
        /// </summary>
        /// <param name="data">Two bytes.</param>
        /// <returns>Value from 0 to 65535.</returns>
        public static int DecodeWord(byte[] data)
        {
            if (data.Length != 2)
            {
                throw new ArgumentException(
                    $"Expected 2 bytes, got {data.Length}.", nameof(data));
            }
            return data[0] | (data[1] << 8);
        }

        /// <summary>
        /// Build the bytes stored from the goal position to the goal
        /// speed. The goal time between them is always 0.
        /// </summary>
        /// <param name="position">Goal position in steps.</param>
        /// <param name="speed">Goal speed in steps/s.</param>
        /// <returns>Six bytes.</returns>
        public static byte[] GoalData(int position, int speed)
        {
            CheckRange(nameof(position), position, 0, PositionMax);
            CheckRange(nameof(speed), speed, 1, SpeedMax);
            var data = new List<byte>();
            data.AddRange(EncodeWord(position));
            data.AddRange(EncodeWord(0));
            data.AddRange(EncodeWord(speed));
            return data.ToArray();
        }

        /// <summary>Build a READ packet.</summary>
        /// <param name="servoId">Target ID.</param>
        /// <param name="address">First memory address.</param>
        /// <param name="length">Number of bytes to read.</param>
        /// <returns>READ packet.</returns>
        public static byte[] ReadPacket(
            int servoId, byte address, byte length)
        {
            return MakePacket(
                servoId, InstructionRead, new[] { address, length });
        }

        /// <summary>Build a WRITE packet.</summary>
        /// <param name="servoId">
        /// Target ID, or <see cref="BroadcastId"/>.
        /// </param>
        /// <param name="address">First memory address.</param>
        /// <param name="data">Bytes to write.</param>
        /// <returns>WRITE packet.</returns>
        public static byte[] WritePacket(
            int servoId, byte address, byte[] data)
        {
            var parameters = new List<byte> { address };
            parameters.AddRange(data);
            return MakePacket(servoId, InstructionWrite, parameters);
        }

        /// <summary>
        /// Build a SYNC WRITE packet, which several servos obey at once.
        /// The packet is a broadcast, so no servo replies to it.
        /// </summary>
        /// <param name="address">
        /// First memory address, the same for all servos.
        /// </param>
        /// <param name="servoIds">Target IDs.</param>
        /// <param name="data">
        /// Bytes to write to each servo, all of the same length.
        /// </param>
        /// <returns>SYNC WRITE packet.</returns>
        public static byte[] SyncWritePacket(
            byte address, int[] servoIds, byte[][] data)
        {
            if (servoIds.Length == 0 || servoIds.Length != data.Length)
            {
                throw new ArgumentException(
                    "SYNC WRITE needs data for every servo.", nameof(data));
            }
            int length = data[0].Length;
            var parameters = new List<byte> { address, (byte)length };
            for (int i = 0; i < servoIds.Length; i++)
            {
                if (data[i].Length != length)
                {
                    throw new ArgumentException(
                        "SYNC WRITE needs data of one common length.",
                        nameof(data));
                }
                parameters.Add((byte)servoIds[i]);
                parameters.AddRange(data[i]);
            }
            return MakePacket(
                BroadcastId, InstructionSyncWrite, parameters);
        }

        /// <summary>
        /// List the problems reported by the error byte of a reply.
        /// </summary>
        /// <param name="error">Error byte.</param>
        /// <returns>
        /// Names of the set bits; unknown bits are listed by number.
        /// </returns>
        public static List<string> DescribeError(byte error)
        {
            var problems = new List<string>();
            for (int bit = 0; bit < 8; bit++)
            {
                if ((error & (1 << bit)) != 0)
                {
                    problems.Add(bit < ErrorNames.Length
                        ? ErrorNames[bit] : $"bit {bit}");
                }
            }
            return problems;
        }

        /// <summary>Build an instruction packet.</summary>
        /// <param name="servoId">Target ID.</param>
        /// <param name="instruction">Instruction code.</param>
        /// <param name="parameters">Parameter bytes.</param>
        /// <returns>Packet including header and checksum.</returns>
        private static byte[] MakePacket(
            int servoId, byte instruction, ICollection<byte> parameters)
        {
            CheckRange(nameof(servoId), servoId, 0, BroadcastId);
            var packet = new byte[parameters.Count + 6];
            packet[0] = HeaderByte;
            packet[1] = HeaderByte;
            packet[2] = (byte)servoId;
            packet[3] = (byte)(parameters.Count + 2);
            packet[4] = instruction;
            parameters.CopyTo(packet, 5);
            packet[packet.Length - 1] = Checksum(packet);
            return packet;
        }

        /// <summary>
        /// Throw an exception if a value is outside its limits.
        /// </summary>
        /// <param name="name">Name of the value.</param>
        /// <param name="value">Value to check.</param>
        /// <param name="low">Smallest allowed value.</param>
        /// <param name="high">Largest allowed value.</param>
        private static void CheckRange(
            string name, int value, int low, int high)
        {
            if (value < low || value > high)
            {
                throw new ArgumentOutOfRangeException(
                    name, value, $"Must be {low} to {high}.");
            }
        }
    }
}
