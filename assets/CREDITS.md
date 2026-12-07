# Asset credits

All files in this folder come from [Poly Haven](https://polyhaven.com) and are released under CC0 (public domain).

| File | Source asset | Changes |
|---|---|---|
| `sky.jpg` | [Kloofendal 48d Partly Cloudy (Pure Sky)](https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky), tonemapped JPG | Resized to 4096×2048 |
| `sky_env.png` | Same HDRI, 1k HDR | RGBE pixels repacked losslessly into a PNG (used for lighting) |
| `grass.jpg` | [Leafy Grass](https://polyhaven.com/a/leafy_grass), diffuse | Resized to 1024×1024 |
| `sand.jpg` | [Dense Sand](https://polyhaven.com/a/dense_sand), diffuse | Resized to 1024×1024 |

## Course data

| File | Source | Licence |
|---|---|---|
| `courses/pebble7.json` | Hole outlines, tees, bunkers and coastline from [OpenStreetMap](https://www.openstreetmap.org/copyright) | © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/) |
| `courses/pebble7.json` (elevation) | [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (Terrarium, zoom 15), from USGS 3DEP and other public sources | See the dataset's attribution list |

Built with `tools/build_osm_hole.py`. "Pebble Beach" is a trademark of its owner; this is an unofficial fan recreation for personal use.
| `courses/temecula/hole1.json` | Streets, buildings, trees and Murrieta Creek in Old Town Temecula from [OpenStreetMap](https://www.openstreetmap.org/copyright); terrain from AWS Terrain Tiles | © OpenStreetMap contributors, ODbL 1.0 |

Built with `tools/build_city_hole.py` (city holes) and `tools/build_osm_hole.py` (mapped golf courses).
