# Documents

**Nearly everything in this folder is about the networks and the offline reconstruction ("Lines").** The one exception is the [handheld report](progress/thor/README.md). How ZeroSR works on a device is described in the
[Neuron+ repository](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/README.md).

## Guides

| Page | What it explains |
|---|---|
| [A worked example](offline-reconstruction.md) | One rope in one game scene, from the small frames to the large picture |
| [Inside the pipeline](offline-pipeline.md) | Every step with its shader: network, motion search, history, final pass |
| [Comparing your own network](comparing-networks.md) | Export frames, run your network, put the result through the same history |

## Records

Results as they were on their day. Later versions can give other numbers.

| Page | What was measured |
|---|---|
| [First measurements](offline-results.md), [illustrated PDF](ZeroSR.pdf) | The first two controllers, Pivot 2 and Lines, on OpenMW. [Hashes of all streams](streams.json) |
| [Grid with Lines 4](progress/rc1/README.md) | 87 comparisons of the networks, and timings on a PC |
| [Grid on OpenMW](progress/grid/README.md) | Where Grid helps and where it hurts |
| [The Arena series](progress/README.md) | What each version of the Windows viewer changed: [camera turns](progress/camera/README.md), [short histories](progress/history/README.md), [colour](progress/color/README.md), [stroke direction](progress/steering/README.md), [the compass](progress/compass/README.md), [moving text](progress/lettering/README.md), [foliage](progress/gale/README.md) |
| [Merlin and jitter on a handheld](progress/thor/README.md) | The device methods on an AYN Thor, 1–2 January 2027: GPU time on two drivers, GPU and NPU together, Skyrim, six games with the jitter layer, and HDR limits |
| [Picture gallery](gallery.md) | The older viewers with their downloads |
