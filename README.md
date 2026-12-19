# Cinder (pygame)

Desktop fork of Cinder. An orange cat eats cement for health and tunnels a basement. Rebar cannot be chewed. Hecklers, sunlight, potatoes, and spiders get in the way.

## AppImage

`Cinder-x86_64.AppImage` is included in this repository. Rebuild it after level changes so the packaged game picks them up.

```sh
chmod +x Cinder-x86_64.AppImage
./Cinder-x86_64.AppImage
```

WASD or arrows. Hold into pale cement to chew. Enter starts, E opens the level editor, Esc pauses, M mutes.

## From source

```sh
pip install -r cinder_pygame/requirements.txt
python -m cinder_pygame
python -m cinder_pygame --edit
```

## Levels

Levels are text files in `cinder_pygame/levels/`, played in filename order. One character is one cell. `********` is a row of eight cement blocks. Lines starting with `;` are notes. `; quota: 8` is how much cement you must eat before the hatch opens. `; quota: auto` means all of it.

| Character | Part |
| --- | --- |
| `.` or space | floor |
| `*` | cement |
| `#` | rebar |
| `H` | hatch |
| `S` | sunbeam (the floor burns) |
| `@` | cat |
| `P` | potato |
| `!` | heckler |
| `8` | spider |
| `O` | roaming sun |

From the title screen choose **Edit levels**. Click or drag to paint, right-click to erase, Ctrl+S to save, T to play the map you are looking at. The arrows beside the filename change levels. **Random** rolls a new basement from the old generator (R). **Menu** goes back (Esc does too). Edits made from a source checkout save back into `cinder_pygame/levels/`. The AppImage saves into `~/.cinder/levels/`. `CINDER_LEVELS` points either place somewhere else.

There are 30 floors. The first five are hand drawn. The rest were rolled by the old generator. Clearing the last floor ends the run.

## Rebuild

```sh
./build-appimage.sh
```

The machine that builds the image needs the `file` command.
