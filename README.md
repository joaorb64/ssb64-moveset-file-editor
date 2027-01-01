# ssb64-moveset-file-editor
View and edit Super Smash Bros. (64) moveset BIN files

## Running it
Download `SSB64MovesetEditor.zip` from the [latest release](https://github.com/joaorb64/ssb64-moveset-file-editor/releases/latest)
and extract it.

* **Windows:** run `run.bat`
* **Linux:** run `./run.sh`

Nothing needs to be installed: the first start downloads [uv](https://docs.astral.sh/uv/), Python and the packages
into the folder. The editor offers to update itself when a newer release is out (Help → Check for Updates).
A git checkout runs the same way and is updated with git.

## Frame column
The game frame each command runs on, following the speed commands (`D0`, and Smash Extra's `DF`, which applies on
the frame that runs it). Hover a frame to see the animation frame. Tick **Action draws frame 0** for dash and ledge
attacks. Commands after a Pause Script have no frame: they wait for the animation to loop.

Subroutines, gotos and parallel scripts are not followed.
