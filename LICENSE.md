# License

Copyright 2026 the ZeroSR contributors.

The original source code and documentation of ZeroSR in this repository are licensed under either of these, at your option:

- the Apache License, Version 2.0: [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt)
- the GNU General Public License, version 2 or any later version: [LICENSES/GPL-2.0-or-later.txt](LICENSES/GPL-2.0-or-later.txt)

As an SPDX expression: `Apache-2.0 OR GPL-2.0-or-later`. This is the dual license that ZeroFG and ZeroFG Neuron+ use.

Chosen on 19 December 2026. The ZeroFG lab suggested it in its notes and the repository owner agreed.

## What it covers

Shader, C++ and Python sources, build and test scripts, and the text of the documentation, as far as the contributors wrote them. That includes the motion record format shared with ZeroFG Neuron+ (`motion_pair.h`, `neuron_pair.h` and `neuron_motion.cpp` in [shared_motion](shared_motion)).

## What it does not cover

| Material | Where | Terms |
|---|---|---|
| Model weights, and any table or file made from them | Wherever they are. Known examples: the `.z15`, `.z20`, `.g15` and `.g20` files in [networks](networks) and every `*_weights.hlsl` file | Not licensed by this file. [networks/NOTICE.txt](networks/NOTICE.txt) carries the Sintel and ArtCNN credits that travel with the direct models. Their terms are still to be settled. |
| Pictures and the PDF | Every `*.png` and `*.pdf`, all under [docs](docs) | Not licensed by this file. Many show renders of a commercial game. |
| Release downloads | The Releases page of this repository | Not licensed by this file. |
| Anything else taken or adapted from another project | Wherever it is | That project's terms. This file licenses only what the contributors wrote. |
| Binaries | None are in this repository | SDKs, drivers and vendor libraries are external and under their own terms. This file grants nothing in them and says nothing about a binary built with them. |
