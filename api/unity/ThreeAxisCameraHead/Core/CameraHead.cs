using System;
using System.Diagnostics;
using System.Linq;
using System.Threading;

namespace ThreeAxisCameraHead
{
    /// <summary>The 3-axis camera head on a serial port.</summary>
    /// <remarks>
    /// <para>
    /// Creating the object opens the port and checks that all three
    /// servos reply. Nothing is written to the servos until
    /// <see cref="Enable"/> is called. Use the object from one thread
    /// only, and close it when done; a <c>using</c> statement does so
    /// automatically. Methods wait for the servos, so do not call them from
    /// the main thread of Unity; <c>HeadFollower</c> shows how.
    /// </para>
    /// <para>
    /// If the program is killed or the cable is unplugged, the torque
    /// stays on. Connect again and call <see cref="Disable"/>, or switch
    /// off the power supply of the servos.
    /// </para>
    /// <para>
    /// Every method that waits for a reply can throw
    /// <see cref="NoReplyException"/> or <see cref="ServoException"/>,
    /// and every method can throw the exceptions of
    /// <c>System.IO.Ports.SerialPort</c> when the port stops working.
    /// </para>
    /// </remarks>
    public sealed class CameraHead : IDisposable
    {
        private const int PositionCenter = 2048;
        private const float DegreesPerStep = 360f / 4096f;

        // The head has arrived at the center when every servo is this
        // close to it, in steps.
        private const int HomeTolerance = 5;

        private readonly IHeadPort _port;
        private readonly HeadSettings _settings;
        private readonly ServoBus _bus;
        private readonly int[] _servoIds;

        /// <summary>
        /// Open the port with the default settings and check the servos.
        /// </summary>
        /// <param name="portName">
        /// Name of the serial port of the servo adapter.
        /// </param>
        public CameraHead(string portName)
            : this(portName, new HeadSettings())
        {
        }

        /// <summary>Open the port and check the servos.</summary>
        /// <param name="portName">
        /// Name of the serial port of the servo adapter.
        /// </param>
        /// <param name="settings">Settings.</param>
        /// <exception cref="ArgumentException">
        /// A setting is outside its limits.
        /// </exception>
        public CameraHead(string portName, HeadSettings settings)
            : this(new SerialHeadPort(portName, settings.BaudRate), settings)
        {
        }

        /// <summary>Use an open port and check the servos.</summary>
        /// <param name="port">Open port.</param>
        /// <param name="settings">Settings.</param>
        internal CameraHead(IHeadPort port, HeadSettings settings)
        {
            _port = port;
            try
            {
                _settings = settings.CheckedCopy();
                _bus = new ServoBus(port, _settings.ReplyTimeoutS);
                _servoIds = new[]
                {
                    _settings.YawId, _settings.PitchId, _settings.RollId,
                };
                ReadPositions();
            }
            catch
            {
                Close();
                throw;
            }
        }

        /// <summary>
        /// True between <see cref="Enable"/> and <see cref="Disable"/>.
        /// </summary>
        public bool Enabled { get; private set; }

        /// <summary>
        /// Turn the torque on and hold the present position.
        /// </summary>
        /// <remarks>
        /// The motion settings are written first and the goal is set to
        /// the present position, so the head does not jump. If a servo
        /// fails, the torque of all servos is turned off again.
        /// </remarks>
        public void Enable()
        {
            Enabled = true;
            try
            {
                foreach (int servoId in _servoIds)
                {
                    Hold(servoId);
                }
            }
            catch
            {
                Disable();
                throw;
            }
        }

        /// <summary>Turn the torque of all servos off.</summary>
        /// <remarks>
        /// The camera may tilt under its own weight. The servos do not
        /// confirm this command. It also works without
        /// <see cref="Enable"/>.
        /// </remarks>
        public void Disable()
        {
            _bus.WriteAll(Protocol.AddressTorqueEnable, 0);
            Enabled = false;
        }

        /// <summary>Read the present angles of the three axes.</summary>
        /// <remarks>
        /// The servos are read one after another, so the three angles are
        /// not from exactly the same moment.
        /// </remarks>
        /// <returns>Present angles in degrees.</returns>
        public HeadAngles ReadAngles()
        {
            return ToAngles(ReadPositions());
        }

        /// <summary>
        /// Send new goal angles and return without waiting.
        /// </summary>
        /// <remarks>
        /// An angle outside its range is replaced by the end of the
        /// range. The head moves to a far goal at the full
        /// <see cref="HeadSettings.Speed"/>. The servos do not confirm
        /// this command.
        /// </remarks>
        /// <param name="yaw">Yaw angle in degrees.</param>
        /// <param name="pitch">Pitch angle in degrees.</param>
        /// <param name="roll">Roll angle in degrees.</param>
        /// <returns>
        /// The angles that were sent, rounded to servo steps.
        /// </returns>
        /// <exception cref="InvalidOperationException">
        /// The torque is not enabled.
        /// </exception>
        /// <exception cref="ArgumentException">
        /// An angle is not a finite number.
        /// </exception>
        public HeadAngles SetAngles(float yaw, float pitch, float roll)
        {
            RequireEnabled();
            int[] positions =
            {
                GoalPosition(yaw, _settings.YawRange),
                GoalPosition(pitch, _settings.PitchRange),
                GoalPosition(roll, _settings.RollRange),
            };
            SendGoals(positions, _settings.Speed);
            return ToAngles(positions);
        }

        /// <summary>
        /// Move slowly to 0 degrees and wait until the head is there.
        /// </summary>
        /// <remarks>
        /// The torque stays on afterwards, also after an exception or a
        /// cancellation.
        /// </remarks>
        /// <param name="cancellationToken">
        /// Ends the wait early. The head still moves to the center until
        /// the torque is turned off or a new goal is sent.
        /// </param>
        /// <exception cref="InvalidOperationException">
        /// The torque is not enabled.
        /// </exception>
        /// <exception cref="TimeoutException">
        /// The head did not arrive within
        /// <see cref="HeadSettings.HomeTimeoutS"/>.
        /// </exception>
        /// <exception cref="OperationCanceledException">
        /// The wait was canceled.
        /// </exception>
        public void Home(CancellationToken cancellationToken = default)
        {
            RequireEnabled();
            SendGoals(
                new[] { PositionCenter, PositionCenter, PositionCenter },
                _settings.HomeSpeed);
            var clock = Stopwatch.StartNew();
            while (clock.Elapsed.TotalSeconds < _settings.HomeTimeoutS)
            {
                cancellationToken.ThrowIfCancellationRequested();
                if (ReadPositions().All(position =>
                        Math.Abs(position - PositionCenter) <= HomeTolerance))
                {
                    return;
                }
            }
            throw new TimeoutException(
                "The head did not reach the center in time.");
        }

        /// <summary>
        /// Turn the torque off if it was enabled, then close the port.
        /// </summary>
        /// <remarks>
        /// The camera may tilt under its own weight when the torque is
        /// turned off. Closing again does nothing.
        /// </remarks>
        public void Close()
        {
            bool wasEnabled = Enabled;
            Enabled = false;
            try
            {
                if (wasEnabled)
                {
                    Disable();
                }
            }
            finally
            {
                _port.Dispose();
            }
        }

        /// <summary>Same as <see cref="Close"/>.</summary>
        public void Dispose()
        {
            Close();
        }

        /// <summary>Convert servo positions to angles.</summary>
        /// <param name="positions">
        /// Yaw, pitch and roll positions in steps.
        /// </param>
        /// <returns>Angles from the center position.</returns>
        private static HeadAngles ToAngles(int[] positions)
        {
            return new HeadAngles(
                (positions[0] - PositionCenter) * DegreesPerStep,
                (positions[1] - PositionCenter) * DegreesPerStep,
                (positions[2] - PositionCenter) * DegreesPerStep);
        }

        /// <summary>
        /// Convert a goal angle to the nearest servo position inside a
        /// range.
        /// </summary>
        /// <param name="angle">Goal angle in degrees.</param>
        /// <param name="range">Allowed range in degrees.</param>
        /// <returns>Goal position in steps.</returns>
        private static int GoalPosition(
            float angle, (float Min, float Max) range)
        {
            if (float.IsNaN(angle) || float.IsInfinity(angle))
            {
                throw new ArgumentException(
                    $"The angle is not a number: {angle}");
            }
            float limited = Math.Min(Math.Max(angle, range.Min), range.Max);
            return PositionCenter
                + (int)Math.Round(limited / DegreesPerStep);
        }

        /// <summary>
        /// Throw an exception if the torque is not enabled.
        /// </summary>
        private void RequireEnabled()
        {
            if (!Enabled)
            {
                throw new InvalidOperationException(
                    "Call Enable() before moving the head.");
            }
        }

        /// <summary>
        /// Turn the torque of one servo on at its present position.
        /// </summary>
        /// <param name="servoId">ID of the servo.</param>
        private void Hold(int servoId)
        {
            int position = ReadPosition(servoId);
            _bus.Write(
                servoId, Protocol.AddressTorqueLimit,
                Protocol.EncodeWord(_settings.TorqueLimit));
            _bus.Write(
                servoId, Protocol.AddressAcceleration,
                (byte)_settings.Acceleration);
            _bus.Write(
                servoId, Protocol.AddressGoalPosition,
                Protocol.GoalData(position, _settings.Speed));
            _bus.Write(servoId, Protocol.AddressTorqueEnable, 1);
        }

        /// <summary>
        /// Send the goals of the three servos in one packet. The speed is
        /// sent every time, so the slow speed of <see cref="Home"/> does
        /// not stay in the servos.
        /// </summary>
        /// <param name="positions">
        /// Yaw, pitch and roll goals in steps.
        /// </param>
        /// <param name="speed">Highest speed in steps/s.</param>
        private void SendGoals(int[] positions, int speed)
        {
            _bus.SyncWrite(
                Protocol.AddressGoalPosition, _servoIds,
                positions.Select(position =>
                    Protocol.GoalData(position, speed)).ToArray());
        }

        /// <summary>
        /// Read the present positions of the three servos.
        /// </summary>
        /// <returns>Yaw, pitch and roll positions in steps.</returns>
        private int[] ReadPositions()
        {
            return _servoIds.Select(ReadPosition).ToArray();
        }

        /// <summary>Read the present position of one servo.</summary>
        /// <param name="servoId">ID of the servo.</param>
        /// <returns>Present position in steps.</returns>
        private int ReadPosition(int servoId)
        {
            return Protocol.DecodeWord(_bus.Read(
                servoId, Protocol.AddressPresentPosition, 2));
        }
    }
}
