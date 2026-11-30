"""Webots Supervisor bridge synchronizing live SolarSweeper Digital Twin state."""
import json
import urllib.request

try:
    from controller import Supervisor
except ImportError:  # Allow syntax/import inspection outside Webots
    Supervisor = None


def main():
    if Supervisor is None:
        raise RuntimeError("Run inside Webots Python controller runtime.")
    robot = Supervisor()
    timestep = int(robot.getBasicTimeStep())
    x_motor = robot.getDevice("gantry_x_motor")
    roller_motor = robot.getDevice("roller_motor")
    head_motor = robot.getDevice("head_lift_motor")
    roller_motor.setPosition(float("inf"))

    while robot.step(timestep) != -1:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/api/state", timeout=0.05) as resp:
                state = json.loads(resp.read().decode("utf-8"))
            phys = state.get("physics", {})
            x_motor.setPosition(phys.get("x_mm", 0.0) * 0.001)
            head_motor.setPosition(phys.get("head_pivot_deg", 0.0) * 3.14159265 / 180.0)
            roller_motor.setVelocity(phys.get("roller_rpm", 0.0) * 2.0 * 3.14159265 / 60.0)
        except Exception:
            pass


if __name__ == "__main__":
    main()
