[![Validation](https://github.com/arras-energy/arras/actions/workflows/validate.yaml/badge.svg)](https://github.com/arras-energy/arras/actions/workflows/validate.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Farras-energy.github.io%2Farras%2Fcoverage%2Fbadge.json)](https://arras-energy.github.io/arras/coverage/)
[![Documentation](https://github.com/arras-energy/arras/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/arras-energy/arras/actions/workflows/deploy-pages.yml)
[![Docker](https://github.com/arras-energy/arras/actions/workflows/docker.yaml/badge.svg)](https://github.com/arras-energy/arras/actions/workflows/docker.yaml)
[![EC2 image](https://github.com/arras-energy/arras/actions/workflows/ec2.yaml/badge.svg)](https://github.com/arras-energy/arras/actions/workflows/ec2.yaml)

# Welcome

[Arras Energy](https://www.arras.energy/) is a Python port of the [HiPAS GridLAB-D](https://github.com/slacgismo/hipas-gridlabd) version that was developed at SLAC National Accelerator Laboratory with funding from the California Energy Commission and which is supported by the Linux Foundation as an LF Energy project. The original version of [GridLAB-D](https://www.gridlabd.org/) was developed at Pacific Northwest National Laboratory with funding from the US Department of Energy.

## Documentation

See https://arras-energy.github.io/arras for the command line interface and supporting modules.

See https://docs.gridlabd.us/ for documentation of the HiPAS GridLAB-D simulator develop by SLAC for the California Energy Commission.

See https://gridlab-d.readthedocs.io/en/docs/ for documentation of the original GridLAB-D developed by PNNL for the US Department of Energy.

## Model editor

Arras Energy includes a basic user interface that supports the `arras` modules. Running `arras` (with no `--run`; `--edit` is optional) opens the Arras Energy model editor in a browser. Its page manages projects, folders that collect the models, data, runs, and outputs of one study (in `~/arras-projects` unless `--root` or `ARRAS_PROJECTS` says otherwise; the page's projects folder dropdown changes it), and edits the active model of a project in the editors of its modules: a project that uses `module pypower;` edits it in Arras PyPower, the editor of the `arras-pypower` distribution, whose tabs (*Network*, *Case*, *Multistep*) and solvers (*PF* and *OPF*, under *Run ▾*) appear in the page. The page follows [`UIDESIGN.md`](UIDESIGN.md): a top bar with the project name, the projects folder, *Undo*/*Redo*, the active module, and *Run ▾*, which holds the module's solvers and the *QSTS* time series runs of the active model (*Timeseries*, from `starttime` to `stoptime` with dynamic time steps, and *Realtime*, from now with 1-second steps locked to the wall clock; a model saved in another format, such as a PYPOWER `.py` case, is converted to `runs/STEM.glm`, which the run keeps up to date, and whose globals the *Settings* tab changes; the time series that Arras PyPower keeps in such a case are played into the run by players written when it starts); a *Project* tab with *New*, *Open* (including *Archive…*, which opens a project from a zip file), *Save*, *Save as*, *Archive* (downloads the project as a zip file), the files, and the module manager; the module's tabs; and *Results*, *Issues*, *Agent*, and *Settings*. A module whose distribution provides no editor of its own is edited in the default editor: one tab named for the module, a *Class* dropdown that chooses the class shown, and one row of edit boxes for each object, with *New*, *Delete*, *Import*, *Export*, and *Check*. Models whose modules provide no editor open in a text editor that checks them with `arras.model`.

`arras PROJECT` opens a project of the projects folder. `arras FILE.zip` unpacks a project archive, such as one that *Archive* writes, into a new project of the projects folder and opens it. The project is named for the file. When a project of that name exists, `arras` does not replace it, and the command fails.

While the server runs, the terminal takes commands: `open` opens the page in a browser again, `close` closes the open pages (the server keeps running), `save` saves the open project, `save NAME` saves it as project `NAME`, and `quit` stops the server, asking first when there are unsaved changes (`quit --force` does not ask, `quit --save` saves first); `shell` opens a shell in the server's environment, in the projects folder, and `shell ARGS ...` runs a command line there; `help` lists them. Ctrl-C must be pressed twice to stop the server without saving. `arras --no-input` takes no terminal commands, so a single Ctrl-C stops the server, as it does when the server runs without a terminal.

The page server accepts connections from the local machine only, unless `--remote` is given: `arras --remote` listens on every interface and accepts browsers at any address, and `arras --remote MASK` accepts only those whose address is in `MASK` (comma-separated addresses or networks, such as `192.168.1.0/24,10.0.0.5`). The server prints a URL with the machine's host name and the session token for remote browsers. Remote access uses plain HTTP, so use it on trusted networks only.

`arras --docker` runs the page server in a Docker container made from the latest Arras Energy image, `ghcr.io/arras-energy/arras:latest`, and opens the page in a browser when the server answers; only Docker is needed on the machine. It pulls the image (`--no-pull` skips that; `--image IMAGE` or `ARRAS_IMAGE` choose another image), mounts the projects folder (`--root`) in the container, publishes the page port (`--port`, default 8070) and the 20 ports after it, used by module editor servers, on `127.0.0.1` (every interface with `--remote`), and passes the session token to the container. Ctrl-C stops the server and removes the container. The image is built from the repository's `Dockerfile` by the `Docker` workflow on every push to `main` (tag `latest`) and release tag; it holds `arras` and `arras-pypower`, and installs other module distributions when a model loads them. To build and run it without `arras`:

```bash
docker build -t arras .
docker run --rm --user "$(id -u):$(id -g)" -p 127.0.0.1:8070-8090:8070-8090 \
    -v ~/arras-projects:/home/arras/arras-projects arras
```

The container prints the page URL with its session token (set `ARRAS_TOKEN`, at least 16 characters, to choose the token; `ARRAS_EDITOR_PORTS=FIRST-LAST` sets the module editor ports).

The `EC2 image` workflow builds an Amazon EC2 machine image (AMI) from each image that the `Docker` workflow pushes from `main` (or from a chosen tag, run by hand), with the Packer template in `ec2/`. An instance launched from it runs the page server as the service `arras.service` on ports 8070 to 8090; the page URL with its session token, made at first boot, is in `/etc/arras/url` (`sudo cat /etc/arras/url`), and projects are in `/var/lib/arras/projects`. The page is plain HTTP: allow port 8070 to 8090 in the instance's security group only from trusted addresses. The workflow needs the repository variable `AWS_ROLE_ARN` (an IAM role that GitHub OIDC may assume) and optionally `AWS_REGION` (default `us-west-2`), `EC2_AMI_USERS`, and `EC2_KEEP_AMIS` (default 3).

```bash
arras                        # the Arras Energy page, at http://localhost:8070/
arras ieee13                 # open project ieee13 (same as arras -P ieee13)
arras --remote               # let browsers on other machines open the page
arras --remote 192.168.1.0/24  # ... only from addresses in 192.168.1.0/24
arras --docker               # the page server in a Docker container (latest image)
arras --run ieee13           # run the active model of project ieee13
arras --run model.glm        # run a model file
```

A module distribution provides an editor for its module with an `arras.editors` entry point named for the module, whose value is an `arras.editor.Editor`. The editor is a local web server for one file, started with the command `Editor.command()` returns; an editor that sets `Editor.embeds` runs in a frame of the page and exports its tabs, solvers, results, and issues with the page protocol:

```toml
[project.entry-points."arras.editors"]
pypower = "pypower.editor:EDITOR"
```

See the [`arras.editor` documentation](https://arras-energy.github.io/arras/arras/editor.html) for the options, the editor API, the page protocol, and what is not promised. The page is modeled on the front tool of [eudoxys/pptools](https://github.com/eudoxys/pptools).

## URLs

`arras` reads models, modules, data files, and projects from `http` and `https` URLs (see [`arras.urls`](https://arras-energy.github.io/arras/arras/urls.html)):

```bash
arras --run https://example.com/models/ieee13.glm                 # run a model at a URL
arras https://github.com/OWNER/REPO/tree/main/studies/ieee13       # download a project and open it
```

- Models: `arras --run URL`, `Model(URL)`, and `Model.read()` read `.glm` and `.json` URLs. In GLM, `#include "URL"` reads a URL, and a relative `#include` in a model read from a URL is read relative to that URL.
- Modules: `module NAME @ "URL";` installs a module that is not installed from a git repository, a GitHub repository or branch (`https://github.com/OWNER/REPO/tree/BRANCH`), an archive, or a wheel, with `pip`; the URL of a `.py` file is loaded as the Python module `NAME.py`. The URL must be in double quotes.
- Data files: module packages that find their files with `arras.folders.findfile()`, such as the weather files of `climate`, read a URL in place of a file name.
- Projects: the *Download…* button of the Project tab, `arras URL` (or `arras -P URL`), and `Workspace.download()` create a project from a zip or tar archive, a GitHub repository or folder, or one model. *Import URL…* downloads a file into a project folder.

GitHub file pages (`https://github.com/OWNER/REPO/blob/BRANCH/PATH`) are read as their raw files. A downloaded model or module can run code, so read only URLs you trust. `ARRAS_URL_ACCESS=0` turns URL access off; `ARRAS_URL_TIMEOUT` and `ARRAS_URL_MAXSIZE` set the timeout (60 s) and the largest download (256 MiB).

## `gridlabd` modules supported in Arras Energy

Some widely-used `gridlabd` modules are ported to Python packages. A model loads one as `gridlabd` does (with `module NAME;` in GLM or the `module` key in JSON) and its objects work in `arras.Runner` simulations. They are installed in `arras` using their own distributions named `arras-NAME`, in the repositories `arras-energy/arras-NAME`. When a model loads a module that no installed package provides, `arras` looks for the repository `arras-energy/arras-NAME` and, if it exists, installs it with `pip` into the current Python environment, with its dependencies (such as the other modules whose packages it imports) but keeping the installed `arras`, so the first run that loads it needs network access (set `ARRAS_MODULE_INSTALL=0` to turn this off; see `arras.model.install_module()`). A model can name another place to install a module from with `module NAME @ "URL";` (see [URLs](#urls)). Users can also install a module's distribution ahead of time, i.e., using the commands (with an editable `arras`, add `--no-deps` and install the module's other dependencies the same way, since `pip` replaces an editable `arras` with `main`)

```bash
pip install "arras-assert @ git+https://github.com/arras-energy/arras-assert"
pip install "arras-climate @ git+https://github.com/arras-energy/arras-climate"
pip install "arras-commercial @ git+https://github.com/arras-energy/arras-commercial"
pip install "arras-generators @ git+https://github.com/arras-energy/arras-generators"
pip install "arras-powerflow @ git+https://github.com/arras-energy/arras-powerflow"
pip install "arras-pypower @ git+https://github.com/arras-energy/arras-pypower"
pip install "arras-reliability @ git+https://github.com/arras-energy/arras-reliability"
pip install "arras-residential @ git+https://github.com/arras-energy/arras-residential"
pip install "arras-tape @ git+https://github.com/arras-energy/arras-tape"
```

Developers can use the `@COMMIT` syntax to install specific commits, branches, or pull requests, e.g., 

```bash
pip install "arras-assert @ git+https://github.com/arras-energy/arras-assert@COMMIT"
```

### Assert

The `assert` module (distribution `arras-assert`) objects check properties at each time step and stop the simulation when a check fails:

```python
>>> from arras import Model, Runner
>>> m = Model()
>>> m.read_glm("""
... clock { starttime "2020-01-01 00:00:00 UTC"; stoptime "2020-01-01 00:00:00 UTC"; }
... module assert;
... class meter { complex voltage_A[V]; }
... object meter {
...     name "m1";
...     voltage_A 120+1j;
...     object assert { target "voltage_A"; part "mag"; relation "inside"; lower 119; upper 121; };
...     object complex_assert { target "voltage_A"; value 120; operation REAL; within 0.1; };
... }
... """)
>>> Runner(model=m).returncode
0
```

`assert` is a Python keyword, so the package is imported with `importlib.import_module("assert")`. See the [`assert` documentation](https://arras-energy.github.io/arras-assert) for its classes `assert`, `double_assert`, `complex_assert`, `enum_assert`, and `int_assert`, and the differences from gridlabd.

### Climate

The `climate` module (distribution `arras-climate`) gives the weather of a site at each time step, read from a TMY2, TMY3, or CSV weather file, with the solar position, the solar flux on surfaces facing nine directions, the heat index, and an optional cloud model:

```python
>>> from arras import Model, Runner
>>> m = Model()
>>> m.read_glm("""
... clock { starttime "2020-07-01 12:00:00 UTC"; stoptime "2020-07-01 12:00:00 UTC"; }
... module climate;
... object climate { name "site"; tmyfile ""; temperature 90; humidity 0.5; }
... """)
>>> Runner(model=m).returncode
0
>>> m.get_property("site", "temperature")
'90'
```

With `tmyfile ""` the model sets the weather; a file name is searched as given, then in the folders of the `climate::library_path` global. See the [`climate` documentation](https://arras-energy.github.io/arras-climate) for its classes `climate`, `weather`, and `csv_reader`, the class functions, and the differences from gridlabd.

### Tape

The `tape` module (distribution `arras-tape`) plays values from files into a model and records properties to files. The file `-` writes to the run's output:

```python
>>> from arras import Model, Runner
>>> m = Model()
>>> m.read_glm("""
... clock { starttime "2020-01-01 00:00:00 UTC"; stoptime "2020-01-01 02:00:00 UTC"; }
... module tape { csv_header_type NAME; }
... class load { double power[kW]; }
... object load { power 1.5; object recorder { property "power[W]"; file "-"; interval 3600; }; }
... """)
>>> Runner(model=m).stdout
['timestamp,power[W]', '2020-01-01 00:00:00 UTC,+1500 W', '2020-01-01 01:00:00 UTC,+1500 W', '2020-01-01 02:00:00 UTC,+1500 W']
```

The file operations of gridlabd's separate `tape_file` module are part of the `tape` package; the `memory` and `plot` tape modes are not implemented. See the [`tape` documentation](https://arras-energy.github.io/arras-tape) for its classes `player`, `shaper`, `recorder`, `multi_recorder`, `collector`, `histogram`, `group_recorder`, `violation_recorder`, `metrics_collector`, `metrics_collector_writer`, and `multiplayer`, and the differences from gridlabd. 

### Pypower

The `pypower` module (distribution `arras-pypower`) describes a transmission network as PYPOWER case tables (buses, branches, generators, generator costs, DC lines) and solves its power flow, or optimal power flow, whenever its inputs change. Loads, powerplants, powerlines, transformers, shunts, and relays reduce detailed models to those tables, and Python functions in a controllers module can control them:

```python
>>> from arras import Model, Runner
>>> m = Model()
>>> m.read_glm("""
... clock { starttime "2020-01-01 00:00:00 UTC"; stoptime "2020-01-01 00:00:00 UTC"; }
... module pypower;
... object bus { name b1; type REF; baseKV 230 kV; object gen { name g1; Pmax 200 MW; Qmax 100 MVAr; Qmin -100 MVAr; }; }
... object bus { name b2; type PQ; baseKV 230 kV; Pd 50 MW; Qd 20 MVAr; }
... object branch { from b1; to b2; r 0.01; x 0.1; b 0.02; rateA 100 MVA; }
... """)
>>> Runner(model=m).returncode
0
>>> round(float(m.get_property("b2", "Vm")), 4), round(float(m.get_property("g1", "Pg")), 2)
(0.9741, 50.3)
```

PYPOWER 5.1.16, the version gridlabd pins, is vendored in `arras-pypower` as `pypower._pypower`; the `powerflow` module (distribution `arras-powerflow`) uses it too and depends on `arras-pypower` for it. See the [`pypower` documentation](https://arras-energy.github.io/arras-pypower) for its classes `bus`, `branch`, `dcline`, `gen`, `gencost`, `geodata`, `load`, `powerplant`, `powerline`, `relay`, `scada`, `shunt`, `transformer`, and `weather`, the controllers module, and the differences from gridlabd.

### Powerflow

The `powerflow` module (distribution `arras-powerflow`) solves the unbalanced three-phase power flow of a distribution network of nodes and links. It implements all 56 classes of gridlabd's powerflow module: the base classes `powerflow_object`, `node`, and `link`, then `fuse`, `line`, the `overhead_line`, `underground_line`, and `triplex_line` subclasses (matrices from conductors and spacing by Carson's equations), `transformer` and `regulator` (with automatic tap control), `switch` with `recloser` and `sectionalizer`, `capacitor`, `load`, and `meter`, the triplex classes, the weather-driven and scheduled loads, `building`, `substation`, `motor`, `vfd`, the controls (`volt_var_control`, `switch_coordinator`, `load_tracker`), `pole`, `pole_mount`, `ductbank`, `fault_check`, the dump writers, and the library classes; reliability and deltamode are not implemented. gridlabd's Newton-Raphson solver is replaced by the vendored PYPOWER, given the network in phase coordinates (one bus per node phase, the full 3x3 link admittances), so unbalanced flows are solved without a sequence reduction. `solver_method` is `NR` (the default), `FD_XB`, `FD_BX`, or `DC`; `FBS` is deprecated and solved with NR. An unbalanced load on a three-phase node, fed through a link from a swing node:

```
module powerflow { solver_method NR; }
object node { name n1; phases ABCN; nominal_voltage 2401.8; bustype SWING; }
object link { name l1; from n1; to n2; phases ABCN; }
object node { name n2; phases ABCN; nominal_voltage 2401.8; power_A 100000+50000j; power_B 50000; }
```

Node loads (`power_X`, `current_X`, `shunt_X`, wye or delta, or the `constant_*` and ZIP loads of a `load`) are positive when they draw power. The `generators`, `residential`, and `commercial` modules connect their objects to `powerflow` meters and nodes. See the [`powerflow` documentation](https://arras-energy.github.io/arras-powerflow) for the classes, the solver, and the differences from gridlabd.

A distribution can provide other modules the same way, as an `arras.modules` entry point (see [`arras.model`](https://arras-energy.github.io/arras/arras/model.html)).

### Residential

The `residential` module (distribution `arras-residential`) models homes and their loads. It implements all of gridlabd's residential classes: `house` (gridlabd's `house_e`: the equivalent thermal parameter model of the indoor air and mass, the heating, cooling, and fan system, the thermostat, and a panel of circuits with breakers), the enduse loads attached to a house's panel (`ZIPload`, `appliance`, `waterheater`, `lights`, `plugload`, `occupantload`, `refrigerator`, `freezer`, `microwave`, `range`, `clotheswasher`, `dishwasher`, `dryer`, `evcharger`, `evcharger_det`, `thermal_storage`, all deriving from `residential_enduse`), and `rbsa`, a building load on a meter from RBSA load shapes. The classes gridlabd marks experimental keep its defects, which each class's documentation lists. A house takes its weather from a `climate` object and its circuit voltages from its parent `triplex_meter`, to which it adds its panel's loads for the `powerflow` solution. Implicit enduses need loadshapes, which `arras` does not model, so models set `residential::implicit_enduses` to `NONE`:

```
module powerflow;
module residential { implicit_enduses NONE; }
object triplex_meter {
    name meter; phases AS; nominal_voltage 120; bustype SWING;
    object house {
        cooling_setpoint 75; heating_setpoint 68;
        object ZIPload { base_power 1.2; power_fraction 0.6; current_fraction 0.2; impedance_fraction 0.2; };
    };
}
```

See the [`residential` documentation](https://arras-energy.github.io/arras-residential) for the classes and the differences from gridlabd.

### Commercial

The `commercial` module (distribution `arras-commercial`) models commercial buildings: `office` (a single-zone office with an equivalent thermal parameter model, an HVAC thermostat with economizer and auxiliary heat, lights, plugs, an occupancy schedule, and autosized equipment), `multizone` (heat transfer between two offices), `ceus` (a building load built from California Commercial End-Use Survey loadshapes and a ZIP composition per end use, on a powerflow meter), and `parking` (lighting, ventilation, and EV chargers, on a powerflow load):

```
module commercial { warn_control FALSE; }
object office {
    name hq; floor_area 4000 sf; air_temperature 60; schedule "0-6 0-23";
    lights.capacity 10; lights.fraction 1;
}
```

See the [`commercial` documentation](https://arras-energy.github.io/arras-commercial) for the classes and the differences from gridlabd.

### Generators

The `generators` module (distribution `arras-generators`) models distributed generation on `powerflow` networks: `solar` arrays and the `inverter` objects that connect them to a powerflow `meter` or `triplex_meter`, `battery`, `windturb_dg`, and `diesel_dg`. An inverter posts its output to its parent meter in each pass, so the powerflow solution includes it. The array gets its insolation from a `climate` object, or from the model in player mode as here; the inverter converts the DC power with its efficiency (0.9 for `PWM` by default):

```
module powerflow;
module generators;
object node { name n1; phases ABCN; nominal_voltage 2401.8; bustype SWING; }
object link { name l1; from n1; to m1; phases ABCN; }
object meter { name m1; phases ABCN; nominal_voltage 2401.8; }
object inverter {
    name inv; parent m1; inverter_type PWM; generator_mode CONSTANT_PF; generator_status ONLINE; rated_power 10 kVA;
}
object solar {
    name pv; parent inv; SOLAR_TILT_MODEL PLAYERVALUE; Insolation 92.902 W/sf; area 1000 sf;
    panel_type SINGLE_CRYSTAL_SILICON; generator_mode SUPPLY_DRIVEN; generator_status ONLINE;
}
```

Legacy inverters in `CONSTANT_PF` mode and four-quadrant inverters in `CONSTANT_PF` and `CONSTANT_PQ` modes are ported, as are batteries (the internal model under an inverter and the legacy model on a meter), wind turbines driven by a `climate` object, and diesel generators in their constant-voltage and constant-PQ modes; the other modes, the other generators classes, and deltamode are to follow. See the [`generators` documentation](https://arras-energy.github.io/arras-generators) for the classes and the differences from gridlabd.

The `reliability` module (distribution `arras-reliability`) supports studies of the reliability impacts of technologies: `eventgen` objects fault objects of the model at random, manual, added, or external times and restore them, `metrics` objects count the customers each event interrupts and have a powerflow `power_metrics` object compute the IEEE 1366 indices, with a report file, and `cost` objects add up the end-user costs of the outages a `triplex_meter`'s customer sees. `arras-powerflow` does not port faults yet (its links do not publish `create_fault` and `fix_fault`, and its meters do not set `customer_interrupted`), so until it does `eventgen` cannot fault powerflow objects, and `metrics` and `cost` work with the interruptions written to the meters, here by a `tape` player that reads a ten-hour outage from `outage.csv`:

```
module powerflow;
module reliability;
module tape;
object triplex_meter {
    name m; phases AS; nominal_voltage 120; bustype SWING;
    object player { file "outage.csv"; property "customer_interrupted"; };
}
object cost { name c; parent m; type "FOOD|LIGHTS"; }
```

Deltamode is not supported. See the [`reliability` documentation](https://arras-energy.github.io/arras-reliability) for the classes, the module globals, the functions the classes call on the objects of other modules, and the differences from gridlabd.

## Python API

### Globals
`arras.Globals` holds the GridLAB-D global variables with the defaults that `gridlabd` uses. Users get, set, and create globals, and evaluate the `${...}` pseudo-globals and expansions that GLM files use:

```python
>>> from arras import Globals
>>> g = Globals()
>>> g.get("starttime")
'2000-01-01 00:00:00 UTC'
>>> g.expand("${RANGE,1,5,2}")
'1,3,5'
```

See the [`arras.globals` documentation](https://arras-energy.github.io/arras/arras/globals.html) for the full list.

### Classes
`arras.Class` holds GridLAB-D object class definitions. Users register classes, declare properties as a GLM `class { ... }` block does, look up properties through the inheritance chain, and print a class as `gridlabd --modhelp` does:

```python
>>> from arras import Class
>>> node = Class("node", module="powerflow")
>>> node.publish("voltage_A[V]", "complex")
<Property node.voltage_A:complex[V]>
>>> test = Class.declare("test")
>>> test.set_parent(node)
>>> test.add_property("x", "double", unit="MW")
<Property test.x:double[MW]>
>>> test.find_property("voltage_A").oclass.name
'node'
```

See the [`arras.oclass` documentation](https://arras-energy.github.io/arras/arras/oclass.html) for the rules each method follows.

### Units

`arras.Units` is the GridLAB-D unit manager. It reads the same `unitfile.txt` that `gridlabd` uses, derives compound units such as `m/s` on request, and converts values between units with the same dimensions:

```python
>>> from arras import Units
>>> units = Units()
>>> round(units.convert(212,"degF","degC"),3)
99.999
>>> round(units.convert(1,"kWh","Btu"),3)
3412.969
```

See the [`arras.units` documentation](https://arras-energy.github.io/arras/arras/units.html) for the unit file syntax and the gridlabd parsing behaviors it reproduces.

### Model

`arras.Model` holds a gridlabd model: globals, modules, the classes that modules provide and the runtime classes that GLM `class` blocks declare, schedules, filters, and objects keyed on name. Users read and write GLM and gridlabd's JSON format, search objects with regular expressions, add and delete objects, and get and set properties, which are checked against the object's class:

```python
>>> from arras import Model
>>> m = Model()
>>> m.read_glm("""
... class meter { double power[kW]; enumeration {OFF=0, ON=1} status; }
... object meter { name m1; power 1.5 MW; }
... """)
>>> m.get_property("m1", "power")
'1500.0 kW'
>>> m.add_object("meter", "m2", status="ON", parent="m1")
'm2'
>>> m.find("^m")
['m1', 'm2']
>>> m.write_json("model.json")  # doctest: +SKIP
```

### Modules

Module classes come from JSON that gridlabd writes (`gridlabd -o FILE.json` or `gridlabd --modhelp=json MODULE`), read with `Model.load_classes()` or `Model.read_json()`. See the [`arras.model` documentation](https://arras-energy.github.io/arras/arras/model.html) for the value checks, the GLM directives supported, and the differences from gridlabd.

`arras.Module` holds a GridLAB-D module: its version, the classes it registers, and the solvers that keep the simulation clock synchronized. Users attach Python callables to the hooks that gridlabd modules export (`on_sync`, `clock_update`, the deltamode functions, ...) and run the dispatchers, which call every loaded module in load order and combine the results as the gridlabd core does:

```python
>>> from arras import Module
>>> tape = Module("tape", sync=lambda t: t + 3600)
>>> recorder = tape.register_class("recorder", passconfig="BOTTOMUP")
>>> powerflow = Module("powerflow", sync=lambda t: -(t + 60))
>>> Module.syncall(946684800)
-946684860
```

A negative time is a soft event; the earliest time by absolute value is kept. Class heartbeat solvers (`set_heartbeat()`) and the core's internal items (random variables, schedules, loadshapes, transforms, and enduses, added with `Module.add_internal()`) are combined the same way by `Module.internalsyncall()`, which gridlabd runs before each set of object passes. See the [`arras.module` documentation](https://arras-energy.github.io/arras/arras/module.html) for each solver's arguments and the dispatchers' rules.

### Runner

`arras.Runner` solves the quasi-steady time series of a model in Python, as the gridlabd core main loop does, without running `gridlabd`. The `arras --run` command uses it: `arras --run -D NAME=VALUE model.glm -o result.json`, or `arras --run PROJECT` for the active model of a project that is ready to run. Objects get their behavior from GLM event handlers such as `on_sync "python:module.function";`, a Python function called as `function(name, t)` that returns the time of the object's next event. Modules get theirs from the solvers attached to `arras.Module` and from the `on_init(t)` ... `on_term(t)` functions of a Python module `NAME.py` that the model loads with `module NAME;` (a module's `preinit` solver, or `on_preinit(t)`, runs before the objects initialize, and its `postinit` solver, or `on_init(t)`, after them); internal items and class heartbeats are synchronized at each time, as gridlabd does. Users run a simulation in the foreground, or in a background thread with a progress callback that takes any of the optional arguments `timestamp`, `percent`, `stdout`, and `stderr`:

```python
>>> from arras import Runner
>>> done = []
>>> r = Runner("model.glm", background=True, progress=lambda percent: done.append(percent))  # doctest: +SKIP
>>> r.running  # doctest: +SKIP
True
>>> r.wait()  # doctest: +SKIP
0
>>> done[-1]  # doctest: +SKIP
100.0
```

With the global `run_realtime` set (`-D run_realtime=TRUE`), or once the clock reaches `enter_realtime`, the run is in realtime mode, as gridlabd's is: it starts now and takes 1-second time steps locked to the wall clock until `stoptime` or `stop()`.

See the [`arras.runner` documentation](https://arras-energy.github.io/arras/arras/runner.html) for the command line options, the synchronization passes, the handler rules, and the differences from gridlabd.

## Examples

The [`examples/`](examples/) folder holds network models in the formats that `arras` reads: the PYPOWER built-in cases (`examples/pypower`), PowerWorld auxiliary files (`examples/powerworld`), GE PSLF EPC cases (`examples/pslf`), PSS/E RAW cases (`examples/psse`), CYME network databases of the IEEE 13- and 123-node feeders (`examples/cyme`), an EDD DEW/ISM model of the IEEE 13-node feeder (`examples/dew`), a SynerGEE (Synergi Electric) model database and its warehouse (`examples/synergee`), and the PNNL taxonomy feeders in GLM (`examples/taxonomy`). The transmission cases are read as `module pypower` objects, so they need `arras-pypower`:

```bash
arras --run examples/pypower/case14.py
arras --run examples/psse/wecc240.raw -o wecc240.glm
```

The CYME and SynerGEE databases are read as `module powerflow` objects, so they need `arras-powerflow` and a `converters` that includes `converters.arras.cyme` (arras-energy/converters#17) and, for SynerGEE, `converters.arras.synergee` (arras-energy/converters#19); the DEW model likewise needs a `converters` that includes `converters.arras.dew` (arras-energy/converters#21). Each folder's `README.md` records the source, copy date, contents, and license of its files. The taxonomy feeders load with `arras-powerflow` installed once arras-energy/converters#15 is merged; [`examples/taxonomy/README.md`](examples/taxonomy/README.md#status) lists the gridlabd GLM constructs they need.

## Testing

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . pytest pytest-cov
pytest --cov
```

The tests load no gridlabd module package (the tests that name a module `powerflow` register stand-in classes for it), so no module distribution is installed for them, and they install nothing themselves (`conftest.py` turns module installs off). The modules' own tests are in [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert), [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate), [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial), [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators), [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow), [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower), [arras-energy/arras-reliability](https://github.com/arras-energy/arras-reliability), [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential), and [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape). A change to the private modules that the module packages import (`arras._core`, `arras._find`, `arras._values`) is checked against those repositories' tests before it is merged.

See `src/arras/_test/README.md` for what the tests check. The coverage report for `main` is published at https://arras-energy.github.io/arras/coverage/.

## Source Code Repositories

See https://github.com/arras-energy for the project's repositories.
