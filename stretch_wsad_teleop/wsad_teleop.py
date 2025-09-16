#!/usr/bin/env python3

import sys
import termios
import tty
import select
import time
from dataclasses import dataclass

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_srvs.srv import Trigger


@dataclass
class Speeds:
    linear: float = 0.2   # m/s
    angular: float = 1.0  # rad/s


HELP = (
    "WSAD Teleop (hold to move, release to stop)\n"
    "  w: forward   s: backward\n"
    "  a: turn left d: turn right\n"
    "  space/x: stop,  q: quit\n"
)


class RawKB:
    def __init__(self):
        self.fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(self.fd)

    def __enter__(self):
        # Disable echo + canonical mode for immediate character reads
        new = termios.tcgetattr(self.fd)
        new[3] = new[3] & ~(termios.ECHO | termios.ICANON)
        new[6][termios.VMIN] = 0
        new[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSADRAIN, new)
        return self

    def read_key(self, timeout_sec: float = 0.0):
        r, _, _ = select.select([sys.stdin], [], [], timeout_sec)
        if r:
            c = sys.stdin.read(1)
            # Support ESC sequences (arrows) if user presses them
            if c == '\x1b':
                # read two more if available
                if select.select([sys.stdin], [], [], 0.0005)[0]:
                    c += sys.stdin.read(2)
            return c
        return None

    def __exit__(self, exc_type, exc, tb):
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)


class WSADTeleop(Node):
    def __init__(self):
        super().__init__('wsad_teleop')
        self.declare_parameter('topic', '/stretch/cmd_vel')
        self.declare_parameter('linear', 0.2)
        self.declare_parameter('angular', 1.0)
        self.declare_parameter('repeat_stop_timeout', 0.2)  # seconds w/o key to stop
        self.declare_parameter('auto_switch_mode', True)

        self.topic = self.get_parameter('topic').get_parameter_value().string_value
        self.speeds = Speeds(
            linear=float(self.get_parameter('linear').value),
            angular=float(self.get_parameter('angular').value),
        )
        self.stop_timeout = float(self.get_parameter('repeat_stop_timeout').value)
        self.auto_switch_mode = bool(self.get_parameter('auto_switch_mode').value)

        self.pub = self.create_publisher(Twist, self.topic, 10)
        self.last_key_time = 0.0
        self.current_twist = Twist()

        # Try switch to navigation mode so cmd_vel is accepted
        if self.auto_switch_mode:
            self._try_switch_to_nav_mode()

        self.get_logger().info(HELP)

        # Start timer to republish current twist and to stop when no key
        self.timer = self.create_timer(0.05, self._tick)  # 20 Hz

    def _try_switch_to_nav_mode(self):
        try:
            cli = self.create_client(Trigger, '/switch_to_navigation_mode')
            if cli.wait_for_service(timeout_sec=1.0):
                req = Trigger.Request()
                cli.call_async(req)  # no need to block
                self.get_logger().info('Requested switch to navigation mode')
            else:
                self.get_logger().warn('/switch_to_navigation_mode not available; continuing')
        except Exception as e:
            self.get_logger().warn(f'Could not call switch_to_navigation_mode: {e}')

    def _publish(self, vx: float, wz: float):
        msg = Twist()
        msg.linear.x = vx
        msg.angular.z = wz
        self.current_twist = msg
        self.pub.publish(msg)

    def _tick(self):
        # Stop if no key for timeout
        if (time.time() - self.last_key_time) > self.stop_timeout:
            if abs(self.current_twist.linear.x) > 1e-6 or abs(self.current_twist.angular.z) > 1e-6:
                self._publish(0.0, 0.0)

    def run_loop(self):
        with RawKB() as kb:
            while rclpy.ok():
                rclpy.spin_once(self, timeout_sec=0.0)
                key = kb.read_key(timeout_sec=0.05)
                if key is None:
                    continue

                self.last_key_time = time.time()

                if key in ('q', 'Q'):
                    self._publish(0.0, 0.0)
                    break
                if key in (' ', 'x', 'X'):
                    self._publish(0.0, 0.0)
                    continue

                # Compute velocities
                vx, wz = 0.0, 0.0
                if key in ('w', 'W'):
                    vx = self.speeds.linear
                elif key in ('s', 'S'):
                    vx = -self.speeds.linear
                elif key in ('a', 'A'):
                    wz = self.speeds.angular
                elif key in ('d', 'D'):
                    wz = -self.speeds.angular
                elif key == '\x1b[A':  # Up
                    vx = self.speeds.linear
                elif key == '\x1b[B':  # Down
                    vx = -self.speeds.linear
                elif key == '\x1b[D':  # Left
                    wz = self.speeds.angular
                elif key == '\x1b[C':  # Right
                    wz = -self.speeds.angular
                else:
                    # Unknown key; ignore
                    continue

                self._publish(vx, wz)


def main(argv=None):
    rclpy.init(args=argv)
    node = WSADTeleop()
    try:
        node.run_loop()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()

