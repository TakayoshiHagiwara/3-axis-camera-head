using System;
using System.Threading;
using UnityEngine;

namespace ThreeAxisCameraHead
{
    /// <summary>
    /// Moves the camera head so that it follows the rotation of an object,
    /// such as the main camera of a headset.
    /// </summary>
    /// <remarks>
    /// The servos are used from a separate thread, so waiting for them does
    /// not slow down the rendering. An error clears <see cref="follow"/>
    /// and is shown in the Console window. The torque is then turned off,
    /// unless the port stopped working; switch off the power supply of the
    /// servos in that case.
    /// </remarks>
    public sealed class HeadFollower : MonoBehaviour
    {
        /// <summary>Serial port of the servo adapter.</summary>
        [Tooltip("Serial port of the servo adapter.")]
        public string portName = "COM3";

        /// <summary>
        /// Object whose local rotation the head follows.
        /// </summary>
        [Tooltip("The head follows the local rotation of this object.")]
        public Transform target;

        /// <summary>
        /// True to turn the torque on, move to the center and follow the
        /// target. False to turn the torque off.
        /// </summary>
        [Tooltip("On: turn the torque on, move to the center, then follow. "
                 + "Off: turn the torque off. The camera may tilt.")]
        public bool follow;

        private readonly object _goalLock = new object();
        private HeadAngles _goal;
        private Thread _thread;
        private CancellationTokenSource _stop;
        private Exception _error;

        private void Update()
        {
            if (_thread != null && !_thread.IsAlive)
            {
                // The thread only ends by itself after an error.
                follow = false;
            }
            if (follow && target == null)
            {
                Debug.LogError("Set the Target of the HeadFollower.", this);
                follow = false;
            }
            if (!follow)
            {
                StopFollowing();
                return;
            }
            lock (_goalLock)
            {
                _goal = ToHeadAngles(target.localEulerAngles);
            }
            if (_thread == null)
            {
                StartFollowing();
            }
        }

        private void OnDisable()
        {
            StopFollowing();
        }

        /// <summary>
        /// Convert a rotation of Unity to angles of the head.
        /// </summary>
        /// <remarks>
        /// Unity rotates about z, x and y in this order, which is the
        /// order of the axes of the head from the camera to the base.
        /// </remarks>
        /// <param name="euler">Euler angles from 0 to 360 degrees.</param>
        /// <returns>Angles from -180 to 180 degrees.</returns>
        private static HeadAngles ToHeadAngles(Vector3 euler)
        {
            return new HeadAngles(
                yaw: Mathf.DeltaAngle(0, euler.y),
                pitch: -Mathf.DeltaAngle(0, euler.x),
                roll: Mathf.DeltaAngle(0, euler.z));
        }

        /// <summary>Start the thread that uses the servos.</summary>
        private void StartFollowing()
        {
            _stop = new CancellationTokenSource();
            string port = portName;
            CancellationToken token = _stop.Token;
            _thread = new Thread(() => Run(port, token))
            {
                IsBackground = true,
            };
            _thread.Start();
        }

        /// <summary>
        /// Stop the thread, wait until the torque is off and show the
        /// error, if there was one.
        /// </summary>
        private void StopFollowing()
        {
            if (_thread == null)
            {
                return;
            }
            _stop.Cancel();
            _thread.Join();
            _thread = null;
            _stop.Dispose();
            if (_error != null)
            {
                Debug.LogException(_error, this);
                _error = null;
            }
        }

        /// <summary>
        /// Enable the head, move it to the center and follow the goal
        /// until stopped. Runs in its own thread.
        /// </summary>
        /// <param name="port">Name of the serial port.</param>
        /// <param name="token">Tells the thread to stop.</param>
        private void Run(string port, CancellationToken token)
        {
            try
            {
                using (var head = new CameraHead(port))
                {
                    head.Enable();
                    head.Home(token);
                    while (!token.IsCancellationRequested)
                    {
                        HeadAngles goal;
                        lock (_goalLock)
                        {
                            goal = _goal;
                        }
                        head.SetAngles(goal.Yaw, goal.Pitch, goal.Roll);
                        // The servos do not confirm a goal. Reading them
                        // shows that they still work, and waiting for the
                        // replies sets the pace of this loop.
                        head.ReadAngles();
                    }
                }
            }
            catch (OperationCanceledException)
            {
                // Stopped on the way to the center.
            }
            catch (Exception error)
            {
                _error = error;
            }
        }
    }
}
