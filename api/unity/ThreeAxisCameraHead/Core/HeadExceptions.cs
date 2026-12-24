using System;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// Base class of the errors reported by the servos or the bus.
    /// </summary>
    public abstract class HeadException : Exception
    {
        /// <summary>Create the exception.</summary>
        /// <param name="servoId">ID of the servo.</param>
        /// <param name="message">Error message.</param>
        protected HeadException(int servoId, string message)
            : base(message)
        {
            ServoId = servoId;
        }

        /// <summary>ID of the servo.</summary>
        public int ServoId { get; }
    }

    /// <summary>A servo did not reply in time.</summary>
    public sealed class NoReplyException : HeadException
    {
        internal NoReplyException(int servoId)
            : base(servoId,
                   $"No reply from servo {servoId}. Check the wiring, the "
                   + "power supply, the baud rate and the ID.")
        {
        }
    }

    /// <summary>A servo reported a problem in its reply.</summary>
    public sealed class ServoException : HeadException
    {
        internal ServoException(int servoId, byte error)
            : base(servoId,
                   $"Servo {servoId} reported: "
                   + string.Join(", ", Protocol.DescribeError(error)) + ".")
        {
            Error = error;
        }

        /// <summary>Error byte of the reply.</summary>
        public byte Error { get; }
    }
}
