# Notes
Hey there! I'm currently learning Python, and I'll be updating the note files here regularly.

Why not follow me as we learn Python together? I promise you'll find the notes super helpful, especially if you're just starting out.

Python is a great language to learn if you're just starting out.

## Layout

Notes are organized along two orthogonal axes. Each file lives in exactly one place; the
mapping below connects the two axes without duplicating content.

- `libraries/` — how to use a third-party library or tool (one notebook per library).
- `topics/` — knowledge and algorithms, implemented across multiple libraries.
- `assignment/` — self-contained projects (left intact).

Each notebook/script writes its generated files into an `output/` directory next to itself.
Run a notebook or script from its own directory so relative `output/...` paths resolve correctly.

### libraries

| Category | Entries |
| --- | --- |
| numerical | `numpy` (`output/`: npy/npz/txt), `scipy`, `sympy` |
| data | `pandas` (`output/`: csv/xlsx), `pyecharts` (`output/`: html charts) |
| visualization | `matplotlib` |
| ml-frameworks | `scikit-learn`, `pytorch`, `tensorflow` |
| web | `flask.py`, `download_pages.py` (`output/web_pages/`) |
| dev-tools | `git`, `markdown`, `toolchain/` (`pip`, `uv`, `run`) |
| system | `socket/` (chat client/server), `file/`, `terminal/` |

### topics

| Category | Entries |
| --- | --- |
| python-basics | data types, functions, statements, operations, error, module, input/output, OOP, threading & processing, Jupyter magic (`output/`: csv/json/pkl/db/md/log) |
| algorithms | machine learning (incl. merged SVM example), reinforcement learning, operations research, numerical methods, Fourier transform, graph theory, control systems, `sorting/`, `searching/` |

### Topic → libraries cross-reference

| Topic | Libraries used |
| --- | --- |
| machine learning | scikit-learn, matplotlib, numpy |
| operations research | numpy, scipy, ortools, networkx, matplotlib |
| numerical methods | numpy, scipy, sympy, matplotlib |
| Fourier transform | numpy, scipy, sympy, pywt |
| graph theory | networkx, matplotlib |
| control systems | numpy, filterpy |
