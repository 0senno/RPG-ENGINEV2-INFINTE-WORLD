"""Procedural world generation utilities.

This module can generate a new campaign world given a random seed. It creates
a square grid of locations with different terrain types, spawns a handful of
NPCs and seeds a simple quest. Worlds are stored in the database via the
Location and NPC models. You can adjust the WORLD_SIZE, terrain frequencies and
NPC archetypes to suit your game.
"""

import random
from typing import List, Tuple

from sqlalchemy.orm import Session

from .. import models


# Initial size used when first generating a world. After that the world
# dynamically expands as players explore beyond the initial area.
INITIAL_SIZE = 10
TERRAINS = ["plains", "forest", "mountain", "water", "desert"]

NPC_ARCHETYPES = [
    {"name": "Grimwald", "kindness": -0.7, "greed": 0.3, "curiosity": -0.2},
    {"name": "Seraphina", "kindness": 0.8, "greed": -0.5, "curiosity": 0.4},
    {"name": "Rattlebones", "kindness": -0.4, "greed": 0.7, "curiosity": 0.1},
    {"name": "Lilypad", "kindness": 0.2, "greed": -0.3, "curiosity": 0.9},
]


# Global seed used for reproducible infinite world generation. Set by
# ``generate_world`` and used by ``ensure_location_exists``.
GLOBAL_SEED: int | None = None


def generate_world(db: Session, seed: int | None = None) -> None:
    """Initialise the world with a small central area and seed.

    Existing locations and NPCs will be cleared. The seed is stored globally
    so that new tiles generated on demand remain deterministic. Only a
    ``INITIAL_SIZE`` square centered on (0,0) is created initially. As the
    player moves beyond this area, new locations are generated on the fly via
    :func:`ensure_location_exists`.
    """
    global GLOBAL_SEED
    GLOBAL_SEED = seed if seed is not None else random.randrange(1, 1_000_000)
    # Reset RNG for consistent initial grid
    rng = random.Random(GLOBAL_SEED)

    # Clear existing locations and NPCs
    db.query(models.NPC).delete()
    db.query(models.Location).delete()
    db.commit()

    # Create initial square of locations centered around the origin
    half = INITIAL_SIZE // 2
    for x in range(-half, half):
        for y in range(-half, half):
            terrain = rng.choice(TERRAINS)
            loc = models.Location(x=x, y=y, terrain=terrain, discovered=False)
            db.add(loc)
    db.commit()

    # Spawn NPCs at random positions within the initial area
    for arch in NPC_ARCHETYPES:
        npc = models.NPC(
            name=arch["name"],
            kindness=arch["kindness"],
            greed=arch["greed"],
            curiosity=arch["curiosity"],
        )
        npc.x = rng.randint(-half, half - 1)
        npc.y = rng.randint(-half, half - 1)
        db.add(npc)
    db.commit()


def ensure_location_exists(db: Session, x: int, y: int) -> models.Location:
    """Ensure a location exists in the database for the given coordinates.

    If no location exists at (x, y), this function creates one using a terrain
    determined by a pseudo‑random function seeded from the global seed and
    coordinates. This makes infinite world generation deterministic and
    reproducible.
    """
    loc = (
        db.query(models.Location)
        .filter(models.Location.x == x, models.Location.y == y)
        .first()
    )
    if loc:
        return loc
    # Use a deterministic random based on global seed and coordinates
    # Combine seed and coordinates to create a unique seed per tile
    base_seed = GLOBAL_SEED if GLOBAL_SEED is not None else 0
    tile_seed = base_seed + (x * 1315423911) + (y * 2654435761)
    rng = random.Random(tile_seed)
    terrain = rng.choice(TERRAINS)
    loc = models.Location(x=x, y=y, terrain=terrain, discovered=False)
    db.add(loc)
    # Occasionally spawn a random NPC on newly discovered tiles
    if rng.random() < 0.05:  # 5% chance
        arch = rng.choice(NPC_ARCHETYPES)
        npc = models.NPC(
            name=arch["name"] + f"_{abs(x)}_{abs(y)}",
            kindness=arch["kindness"],
            greed=arch["greed"],
            curiosity=arch["curiosity"],
            x=x,
            y=y,
        )
        db.add(npc)
    db.commit()
    return loc
