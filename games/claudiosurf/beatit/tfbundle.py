"""Reads the weights out of a TensorFlow checkpoint without needing TensorFlow.

A checkpoint is a small sorted table ("model.index") that says where each array sits in one
large file ("model.data-00000-of-00001"). Only the features Spleeter's checkpoint uses are
supported: one data file, no compression, 32-bit floats.
"""
import struct

import numpy as np

_MAGIC = 0xDB4775248B80FB57


def _varint(buf, pos):
    shift = value = 0
    while True:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7


def _block(buf, offset, size):
    if buf[offset + size] != 0:
        raise ValueError("compressed checkpoint tables are not supported")
    data = buf[offset:offset + size]
    restarts = struct.unpack("<I", data[-4:])[0]
    end = len(data) - 4 - 4 * restarts
    pos, key, items = 0, b"", []
    while pos < end:
        shared, pos = _varint(data, pos)
        fresh, pos = _varint(data, pos)
        length, pos = _varint(data, pos)
        key = key[:shared] + data[pos:pos + fresh]
        pos += fresh
        items.append((key, data[pos:pos + length]))
        pos += length
    return items


def _message(buf):
    """Decodes one protobuf message into {field number: [values]}."""
    fields, pos = {}, 0
    while pos < len(buf):
        tag, pos = _varint(buf, pos)
        number, kind = tag >> 3, tag & 7
        if kind == 0:
            value, pos = _varint(buf, pos)
        elif kind == 2:
            length, pos = _varint(buf, pos)
            value = buf[pos:pos + length]
            pos += length
        elif kind == 5:
            value = buf[pos:pos + 4]
            pos += 4
        elif kind == 1:
            value = buf[pos:pos + 8]
            pos += 8
        else:
            raise ValueError("unknown field in checkpoint table")
        fields.setdefault(number, []).append(value)
    return fields


def read_index(index_bytes):
    """Returns {variable name: (shape, offset, size in bytes)} for the 32-bit float arrays."""
    if struct.unpack("<Q", index_bytes[-8:])[0] != _MAGIC:
        raise ValueError("not a TensorFlow checkpoint index")
    footer = index_bytes[-48:]
    _, pos = _varint(footer, 0)
    _, pos = _varint(footer, pos)
    offset, pos = _varint(footer, pos)
    size, pos = _varint(footer, pos)
    arrays = {}
    for _, handle in _block(index_bytes, offset, size):
        start, p = _varint(handle, 0)
        length, p = _varint(handle, p)
        for key, value in _block(index_bytes, start, length):
            if not key:
                continue  # the header entry
            entry = _message(value)
            if entry.get(1, [0])[0] != 1:
                continue  # not a 32-bit float array
            shape = tuple(_message(dim).get(1, [0])[0] for dim in _message(entry[2][0]).get(2, [])) if 2 in entry else ()
            arrays[key.decode()] = (shape, entry.get(4, [0])[0], entry[5][0])
    return arrays


def read_array(data_file, spec):
    shape, offset, size = spec
    data_file.seek(offset)
    return np.frombuffer(data_file.read(size), dtype="<f4").reshape(shape)
