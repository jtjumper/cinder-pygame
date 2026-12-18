# Cinder (pygame)

Desktop fork of Cinder. An orange cat eats cement for health and tunnels a basement. Rebar cannot be chewed. Hecklers, sunlight, potatoes, and spiders get in the way.

## AppImage

`Cinder-x86_64.AppImage` is included in this repository.

```sh
chmod +x Cinder-x86_64.AppImage
./Cinder-x86_64.AppImage
```

WASD or arrows. Hold into pale cement to chew. Enter starts, Esc pauses, M mutes.

## From source

```sh
pip install -r cinder_pygame/requirements.txt
python -m cinder_pygame
```

## Rebuild

```sh
./build-appimage.sh
```

The machine that builds the image needs the `file` command.
