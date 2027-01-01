import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import Command
import timing


def frames(*words, **options):
    commands = [Command.GetCommand(w[:2])(w) for w in words]
    runs = timing.simulate(commands, **options)
    return [[f for f, _ in runs.get(i, [])] for i in range(len(commands))]


FLAG = '54000001'           # SetFlag1: something to time
PAUSE = '94000000'


def wait(n):
    return f'{(1 << 26) | n:08X}'


def after(n):
    return f'{(2 << 26) | n:08X}'


class Timing(unittest.TestCase):
    def test_wait_and_after_agree(self):
        self.assertEqual(frames(wait(4), FLAG)[1], frames(after(4), FLAG)[1])
        self.assertEqual(frames(after(4), FLAG)[1], [4])
        self.assertEqual(frames(after(4), FLAG, draws_frame_0=True)[1], [5])

    def test_d0_applies_from_the_next_frame(self):
        # 2x set on frame 4: frame 5 shows animation 6, so After 6 runs on frame 5
        self.assertEqual(frames(after(4), 'D0004000', after(6), FLAG)[3], [5])

    def test_df_applies_on_its_own_frame(self):
        # frame 4 shows animation 5 already, After 7 runs on frame 5
        self.assertEqual(frames(after(4), 'DF004000', after(5), FLAG, after(7), FLAG)[3], [4])
        self.assertEqual(frames(after(4), 'DF004000', after(5), FLAG, after(7), FLAG)[5], [5])

    def test_df_before_anything_advanced(self):
        self.assertEqual(frames('DF004000', wait(4), FLAG), frames('D0004000', wait(4), FLAG))

    def test_animation_only_keeps_wait_counting_frames(self):
        self.assertEqual(frames(wait(4), 'DF013F00', wait(2), FLAG)[3], [6])
        self.assertGreater(frames(wait(4), 'DF003F00', wait(2), FLAG)[3][0], 6)

    def test_loop_passes(self):
        self.assertEqual(frames('80000003', wait(2), FLAG, '84000000')[2], [2, 4, 6])

    def test_never_reached(self):
        self.assertEqual(frames(PAUSE, FLAG)[1], [])
        self.assertEqual(frames('D0000000', wait(2), FLAG)[2], [])

    def test_df_round_trips(self):
        for word in ('DF003FC0', 'DF013F00', 'D0003F80'):
            command = Command.GetCommand(word[:2])(word)
            self.assertEqual(command.ToHex(), word)


if __name__ == '__main__':
    unittest.main()
