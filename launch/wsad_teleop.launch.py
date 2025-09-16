from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package='stretch_wsad_teleop',
            executable='wsad_teleop',
            name='wsad_teleop',
            output='screen',
            parameters=[{
                'topic': '/stretch/cmd_vel',
                'linear': 0.2,
                'angular': 1.0,
                'repeat_stop_timeout': 0.2,
                'auto_switch_mode': True,
            }]
        )
    ])

