"""Pure-Python base32 geohash encoding, decoding, and neighbour cell lookup (Section 4.5)."""
from __future__ import annotations

# Length of the coarse geohash stored as the `grounds` GSI partition key. It must not
# exceed the shortest precision returned by `precision_for_radius_km` (currently 4),
# so every search cell is either exactly one partition or lives inside one.
PARTITION_PRECISION = 4

_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_DECODE_MAP = {ch: idx for idx, ch in enumerate(_BASE32)}

_NEIGHBORS = {
    "right": ("bc01fg45238967deuvhjyznpkmstqrwx", "p0r21436x8zb9dcf5h7kjnmqesgutwvy"),
    "left": ("238967debc01fg45kmstqrwxuvhjyznp", "14365h7k9dcfesgujnmqp0r2twvyx8zb"),
    "top": ("p0r21436x8zb9dcf5h7kjnmqesgutwvy", "bc01fg45238967deuvhjyznpkmstqrwx"),
    "bottom": ("14365h7k9dcfesgujnmqp0r2twvyx8zb", "238967debc01fg45kmstqrwxuvhjyznp"),
}
_BORDERS = {
    "right": ("bcfguvyz", "prxz"),
    "left": ("0145hjnp", "028b"),
    "top": ("prxz", "bcfguvyz"),
    "bottom": ("028b", "0145hjnp"),
}


def encode(latitude: float, longitude: float, precision: int = 6) -> str:
    """Encode WGS84 coordinates into a base32 geohash string."""
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    geohash: list[str] = []
    bits = 0
    ch = 0
    is_even = True

    while len(geohash) < precision:
        if is_even:
            mid = (lon_interval[0] + lon_interval[1]) / 2.0
            if longitude >= mid:
                ch = (ch << 1) | 1
                lon_interval[0] = mid
            else:
                ch = ch << 1
                lon_interval[1] = mid
        else:
            mid = (lat_interval[0] + lat_interval[1]) / 2.0
            if latitude >= mid:
                ch = (ch << 1) | 1
                lat_interval[0] = mid
            else:
                ch = ch << 1
                lat_interval[1] = mid

        is_even = not is_even
        bits += 1
        if bits == 5:
            geohash.append(_BASE32[ch])
            bits = 0
            ch = 0

    return "".join(geohash)


def decode_bounds(geohash: str) -> tuple[float, float, float, float]:
    """Decode geohash into (min_lat, max_lat, min_lon, max_lon)."""
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    is_even = True

    for char in geohash.lower():
        if char not in _DECODE_MAP:
            raise ValueError(f"Invalid geohash character: {char}")
        cd = _DECODE_MAP[char]
        for mask in (16, 8, 4, 2, 1):
            if is_even:
                mid = (lon_interval[0] + lon_interval[1]) / 2.0
                if cd & mask:
                    lon_interval[0] = mid
                else:
                    lon_interval[1] = mid
            else:
                mid = (lat_interval[0] + lat_interval[1]) / 2.0
                if cd & mask:
                    lat_interval[0] = mid
                else:
                    lat_interval[1] = mid
            is_even = not is_even

    return lat_interval[0], lat_interval[1], lon_interval[0], lon_interval[1]


def adjacent(geohash: str, direction: str) -> str:
    """Return the adjacent geohash cell in one of: top, bottom, left, right."""
    gh = geohash.lower()
    if not gh:
        raise ValueError("Geohash must not be empty")
    last_char = gh[-1]
    parent = gh[:-1]
    parity = len(gh) % 2  # 1 = odd length, 0 = even length
    idx = 1 if parity == 1 else 0

    if last_char in _BORDERS[direction][idx] and parent:
        parent = adjacent(parent, direction)

    neighbor_pos = _NEIGHBORS[direction][idx].index(last_char)
    return parent + _BASE32[neighbor_pos]


def neighbors(geohash: str) -> list[str]:
    """Return the 8 neighbouring geohash cells around the given cell."""
    top = adjacent(geohash, "top")
    bottom = adjacent(geohash, "bottom")
    return [
        top,
        adjacent(top, "right"),
        adjacent(geohash, "right"),
        adjacent(bottom, "right"),
        bottom,
        adjacent(bottom, "left"),
        adjacent(geohash, "left"),
        adjacent(top, "left"),
    ]


def precision_for_radius_km(radius_km: float) -> int:
    """Select geohash prefix length whose 3x3 cell grid covers the search radius."""
    if radius_km <= 2.5:
        return 6  # ~1.2km x 0.6km cell -> 3x3 covers > 2.5km comfortably
    if radius_km <= 12.0:
        return 5  # ~4.9km x 4.9km cell -> 3x3 covers > 12km
    return 4      # ~39km x 19.5km cell -> 3x3 covers 50km+


def search_cells(latitude: float, longitude: float, radius_km: float) -> list[str]:
    """Return centre geohash plus its 8 neighbours at a radius-appropriate precision."""
    precision = precision_for_radius_km(radius_km)
    centre = encode(latitude, longitude, precision=precision)
    seen: list[str] = [centre]
    for cell in neighbors(centre):
        if cell not in seen:
            seen.append(cell)
    return seen


def partition_prefix(geohash: str) -> str:
    """Return the coarse geohash prefix used as the GSI partition key."""
    if len(geohash) < PARTITION_PRECISION:
        raise ValueError(f"Geohash '{geohash}' is shorter than {PARTITION_PRECISION} characters")
    return geohash[:PARTITION_PRECISION].lower()


def cell_key_parts(cell: str) -> tuple[str, str | None]:
    """Split a search cell into (GSI partition key, sort-key prefix or None).

    A cell of exactly PARTITION_PRECISION characters is a whole partition; a longer
    cell is a ``begins_with`` range inside its parent partition.
    """
    cell = cell.lower()
    pk = partition_prefix(cell)
    return pk, (cell if len(cell) > PARTITION_PRECISION else None)
