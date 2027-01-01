"""When each command of a moveset script runs, in game frames.

Follows the game: every update the animation advances by the animation speed, then the script
timer drops by the script speed and the commands that are due run.
  Wait n   timer += n            After n   timer = n - animation frame
  D0       new speed from the next update
  DF       new speed already on the update that runs it (Smash Extra)
"""
import struct

import Command

MAX_UPDATES = 3000      # also stops a script that a speed of 0 would stall forever
MAX_STEPS = 20000       # commands run in total: guards against huge loop counts


def _f32(value):
    return struct.unpack('>f', struct.pack('>f', value))[0]


def simulate(commands, draws_frame_0=False):
    """-> {command index: [(frame, animation frame), ...]}, one entry per time it runs.

    Commands that never run (after a Pause Script, or stalled by a speed of 0) have no entry.
    Most attacks play their first two updates on the frame they start, so frame n is update n.
    With draws_frame_0 (dash attack, ledge attacks...) frame n is update n - 1.
    """
    runs = {}
    anim, script_speed, anim_speed, timer = 0.0, 1.0, 1.0, 0.0
    loops = []          # [index of the first command in the loop, passes left]
    index = steps = 0

    for update in range(MAX_UPDATES):
        if update:
            anim = _f32(anim + anim_speed)
            timer = _f32(timer - script_speed)
        frame = update + 1 if draws_frame_0 else max(1, update)

        while timer <= 0 and index < len(commands) and steps < MAX_STEPS:
            command = commands[index]
            runs.setdefault(index, []).append((frame, anim))
            index += 1
            steps += 1

            if isinstance(command, Command.WAIT):
                timer = _f32(timer + command.time.value)
            elif isinstance(command, Command.AFTER):
                timer = _f32(command.time.value - anim)
            elif isinstance(command, Command.SET_FRAME_SPEED_MULTIPLIER):
                # only the upper half of the float is stored
                speed = struct.unpack('>f', struct.pack('>f', command.fsm.value)[:2] + b'\0\0')[0]
                animation_only = command.speed_flag.value != 0
                if command.same_frame and update and anim != 0:
                    if not animation_only:
                        timer = min(_f32(timer - _f32(speed - script_speed)), 0.0)
                    anim = _f32(anim + _f32(speed - anim_speed))
                    runs[index - 1][-1] = (frame, anim)
                anim_speed = speed
                if not animation_only:
                    script_speed = speed
                elif script_speed == 1.0:
                    # the game nudges a script speed of 1.0 so that it still resets it later
                    script_speed = 1.0000001192092896
            elif isinstance(command, Command.LOOP_START):
                loops.append([index, command.iterations.value])
            elif isinstance(command, Command.LOOP_END) and loops:
                loops[-1][1] -= 1
                if loops[-1][1] > 0:
                    index = loops[-1][0]
                else:
                    loops.pop()
            elif isinstance(command, Command.PAUSE_SCRIPT):
                return runs     # resumes when the animation loops, which a moveset file can't tell

        if index >= len(commands) or steps >= MAX_STEPS:
            break
    return runs
