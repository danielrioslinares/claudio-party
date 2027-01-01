"""Writes Spleeter's five-instrument network as an ONNX file, without its weights.

The result (beatit/data/spleeter5.onnx) is only the wiring. The weights stay in Deezer's own
download; beatit/split.py copies them from there into the order listed in spleeter5.json the
first time a song is analysed. Run this only when the wiring has to change:

    python tools/build_spleeter_onnx.py path/to/pretrained_models/5stems/model.index
"""
import json
import pathlib
import sys

import onnx
from onnx import TensorProto, helper

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit.tfbundle import read_index  # noqa: E402

INSTRUMENTS = ["vocals", "piano", "drums", "bass", "other"]  # the order inside the checkpoint
arrays = read_index(pathlib.Path(sys.argv[1]).read_bytes())
nodes, weights, manifest, position = [], [], [], 0
counters = {"conv2d": 0, "conv2d_transpose": 0, "batch_normalization": 0}


def layer(kind):
    number = counters[kind]
    counters[kind] += 1
    return kind if number == 0 else f"{kind}_{number}"


def weight(name, order=None):
    """Registers one array: where it comes from, how its axes are reordered, where it goes."""
    global position
    shape = arrays[name][0]
    target = [shape[i] for i in order] if order else list(shape)
    size = 4
    for n in shape:
        size *= n
    tensor = TensorProto(name=name, data_type=TensorProto.FLOAT, dims=target, data_location=TensorProto.EXTERNAL)
    for key, value in (("location", "spleeter5.bin"), ("offset", position), ("length", size)):
        tensor.external_data.add(key=key, value=str(value))
    weights.append(tensor)
    manifest.append({"name": name, "order": order, "offset": position, "size": size})
    position += size
    return name


def node(kind, inputs, name, **attributes):
    nodes.append(helper.make_node(kind, inputs, [name], name=name, **attributes))
    return name


def normalise(source, tag):
    base = layer("batch_normalization")
    parts = [weight(f"{base}/{part}") for part in ("gamma", "beta", "moving_mean", "moving_variance")]
    return node("BatchNormalization", [source, *parts], f"{tag}/norm", epsilon=0.001)


def down(source, tag):
    base = layer("conv2d")
    return node("Conv", [source, weight(f"{base}/kernel", [3, 2, 0, 1]), weight(f"{base}/bias")], f"{tag}/conv",
                kernel_shape=[5, 5], strides=[2, 2], pads=[1, 1, 2, 2])


def up(source, tag):
    base = layer("conv2d_transpose")
    out = node("ConvTranspose", [source, weight(f"{base}/kernel", [3, 2, 0, 1]), weight(f"{base}/bias")], f"{tag}/up",
               kernel_shape=[5, 5], strides=[2, 2], pads=[1, 1, 2, 2])
    return normalise(node("Elu", [out], f"{tag}/elu"), tag)


logits = []
for instrument in INSTRUMENTS:
    raw, source = [], "mix"
    for depth in range(6):
        tag = f"{instrument}/down{depth + 1}"
        raw.append(down(source, tag))
        source = node("Elu", [normalise(raw[-1], tag)], f"{tag}/elu")  # the last one is unused, as in Spleeter
    source = raw[5]
    for depth in range(6):
        out = up(source, f"{instrument}/up{depth + 1}")
        source = node("Concat", [raw[4 - depth], out], f"{instrument}/join{depth + 1}", axis=1) if depth < 5 else out
    base = layer("conv2d")
    out = node("Conv", [source, weight(f"{base}/kernel", [3, 2, 0, 1]), weight(f"{base}/bias")], f"{instrument}/logit",
               kernel_shape=[4, 4], dilations=[2, 2], pads=[3, 3, 3, 3])
    logits.append(node("Unsqueeze", [out, "one"], f"{instrument}/stack"))
node("Concat", logits, "logits", axis=1)
node("Softmax", ["logits"], "masks", axis=1)

while True:  # drops the steps nobody uses: the last activation on the way down, then its normalisation
    used = {name for item in nodes for name in item.input} | {"masks"}
    kept = [item for item in nodes if item.output[0] in used]
    if len(kept) == len(nodes):
        break
    nodes = kept
skipped = [m["name"] for m in manifest if m["name"] not in used]
weights = [w for w in weights if w.name in used]

graph = helper.make_graph(
    nodes, "spleeter5",
    [helper.make_tensor_value_info("mix", TensorProto.FLOAT, ["chunks", 2, 512, "bins"])],
    [helper.make_tensor_value_info("masks", TensorProto.FLOAT, ["chunks", 5, 2, 512, "bins"])],
    [helper.make_tensor("one", TensorProto.INT64, [1], [1]), *weights],
)
model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], producer_name="claudiosurf")
model.ir_version = 9
data = ROOT / "beatit" / "data"
onnx.save(model, str(data / "spleeter5.onnx"))
(data / "spleeter5.json").write_text(json.dumps({"instruments": INSTRUMENTS, "bytes": position, "weights": manifest}))
print(f"{len(nodes)} steps, {len(weights)} arrays, {position / 1e6:.0f} MB of weights, unused arrays: {len(skipped)}")
print("wiring file:", (data / "spleeter5.onnx").stat().st_size, "bytes")
