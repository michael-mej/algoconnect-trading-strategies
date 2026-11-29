"""Read the supplied Databento minute bars for Exxon and Tesla."""

from struct import unpack_from

import numpy as np
import pandas as pd
import zstandard


SYMBOLS = ("XOM", "TSLA")
RECORD = np.dtype([
    ("length", "u1"), ("rtype", "u1"), ("publisher", "<u2"),
    ("id", "<u4"), ("ts", "<u8"), ("open", "<i8"), ("high", "<i8"),
    ("low", "<i8"), ("close", "<i8"), ("volume", "<u8"),
])


def read_mappings(metadata):
    """Read effective-dated raw symbol to instrument ID mappings in DBN v1."""
    schema_length = unpack_from("<I", metadata, 100)[0]
    offset = 104 + schema_length
    for _ in range(3):  # Requested, partial and missing symbol lists.
        count = unpack_from("<I", metadata, offset)[0]
        offset += 4 + 22 * count
    count = unpack_from("<I", metadata, offset)[0]
    offset += 4
    result = []
    for _ in range(count):
        symbol, intervals = unpack_from("<22sI", metadata, offset)
        symbol = symbol.rstrip(b"\0").decode("ascii")
        offset += 26
        for _ in range(intervals):
            start, end, identifier = unpack_from("<II22s", metadata, offset)
            offset += 30
            if symbol in SYMBOLS:
                result.append((symbol, start, end, int(identifier.rstrip(b"\0"))))
    if offset != len(metadata) or {record[0] for record in result} != set(SYMBOLS):
        raise ValueError("Unexpected DBN v1 metadata or missing requested stocks.")
    return result


def load_bars(path):
    """Load regular-session New York trade bars, validating the input schema."""
    chunks = []
    with path.open("rb") as source, zstandard.open(source, "rb") as stream:
        header = stream.read(8)
        if header[:4] != b"DBN\x01":
            raise ValueError("Expected the supplied zstd-compressed DBN v1 file.")
        metadata = stream.read(unpack_from("<I", header, 4)[0])
        if metadata[:16].rstrip(b"\0") != b"XNAS.ITCH" or unpack_from("<H", metadata, 16)[0] != 6:
            raise ValueError("Expected XNAS.ITCH OHLCV-1m data.")
        mappings = read_mappings(metadata)
        ids = sorted({record[3] for record in mappings})
        while payload := stream.read(RECORD.itemsize * 150_000):
            records = np.frombuffer(payload, dtype=RECORD)
            if not ((records["length"] == 14) & (records["rtype"] == 33)).all():
                raise ValueError("Unexpected record in OHLCV-1m stream.")
            records = records[np.isin(records["id"], ids)]
            ts = pd.to_datetime(records["ts"], utc=True).tz_convert("America/New_York")
            minute = ts.hour * 60 + ts.minute
            date_codes = ts.year * 10000 + ts.month * 100 + ts.day
            early = date_codes.isin([20211126, 20221125, 20230703, 20231124, 20240703,
                                     20241129, 20241224, 20250703, 20251128, 20251224])
            mask = (minute >= 570) & (minute < np.where(early, 780, 960))
            records = records[mask]
            ts = ts[mask]
            date_number = ts.year * 10_000 + ts.month * 100 + ts.day
            for symbol, start, stop, identifier in mappings:
                matched = (records["id"] == identifier) & (date_number >= start) & (date_number < stop)
                if matched.any():
                    stock = records[matched]
                    chunks.append(pd.DataFrame({
                        "date": ts[matched].tz_localize(None).normalize(),
                        "minute": minute[mask][matched],
                        "symbol": symbol,
                        "open": stock["open"] / 1e9,
                        "close": stock["close"] / 1e9,
                        "volume": stock["volume"],
                    }))
    if not chunks:
        raise ValueError("No usable stock bars loaded.")
    return pd.concat(chunks, ignore_index=True).sort_values(["date", "symbol", "minute"])
