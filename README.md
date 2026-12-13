
# KFO-Server

KFO-Server is the official Python-based server for Attorney Online, forked from tsuserver3.

## Server setup

In order to set up the server, you must follow these instructions. This assumes you are familiar with using a terminal.

### Install Python

* Install the [latest version of Python](https://www.python.org/downloads/). You will need Python 3.11 or newer.
* If you run Windows, make sure to check the "Add Python to PATH" and install pip checkboxes in the installer
* If you run anything other than Windows, you should read "Advanced setup instructions" below.

### Download server software

We recommend [Git](https://git-scm.com/downloads/guis) for downloading the server software.
This makes it easier to update the server later. In order to use Git, just clone the respository.

If you don't want to use Git, you can download the latest zip of KFO-Server [here](https://github.com/Killing-Fever-Online/KFO-Server/archive/refs/heads/master.zip). Extract it and put it wherever you want.

### Install dependencies

In order to install dependencies, you will need to open a terminal.

On Windows, you can do this by pressing Win+R, typing in `cmd`, and pressing Enter.
On Linux, you can do this by pressing Ctrl+Alt+T.

You should then navigate to the folder where the server is located.

Take note that depending on your operating system, the command for python may be python3 or python.
You should also verify the version by running `python --version` or `python3 --version`.

First, we need to create the virtual environment. This can be done by running the following command:

```bash
python -m venv venv
```

Then, we need to activate the virtual environment.
If you're on a unix system (bash or similar), you can run the following command:

```bash
./venv/bin/pip install -r requirements.txt
```

If you're on Windows (cmd), you may have to do this instead:

```batch
venv\Scripts\pip install -r requirements.txt
```

### Configure tsuserver

* Copy `config_sample` to `config`
* Edit the values in the `.yaml` files to your liking.
* Be sure to check your YAML file for syntax errors. Use this website: <http://www.yamllint.com/>
  * *Use spaces only; do not use tabs.*
* You don't need to copy characters into the `characters` folder *unless* you specifically chose to disable iniswapping in an area (in `areas.yaml`). In this case, all tsuserver needs to know is the `char.ini` of each character. It doesn't need sprites.

### Run

You can run the server using one of the helper scripts `start-unix.sh` or `start-windows.bat`.
They run the server using the local environment.

To stop the server, press Ctrl+C in the terminal.

## Using Docker

You can also use docker to run KFO-server. First you need to install [Docker](https://get.docker.com/) and [Docker Compose](https://docs.docker.com/compose/install/).

Once you have everything configured, do `docker-compose up`. It will build the image and start tsuserver up for you. If you accidentally restart the server, the container will automatically start back up. If you're not understanding why it's starting, try starting it up manually:

## Documentation

To view the docs on your own computer, do these two things:

1. Run `python scripts/generate_docs.py`. This creates the doc pages for you.
2. Run `venv\Scripts\python.exe -m mkdocs serve` (on Linux, use `venv/bin/python -m mkdocs serve` instead). Then open the link it shows you in your browser.

That's it - you can read the site just like it would appear online. The rest is handled by the github workflow file.

## Network layer (aolib)

Every AO2 packet is encoded and decoded by [aolib](https://github.com/AttorneyOnline/aolib); the
server has no hand-rolled packet framing left. Both wire forms are supported, and a client that
speaks JSON is switched over automatically on its first `{` frame.

* **Typed sends.** Build a packet dict and hand it to the client/area/server broadcast helpers:
  `client.send_packet("HP", {"bar": "defense", "value": 5})`,
  `area.send_packet(...)`, `area.send_owner_packet(...)`,
  `area_manager.send_broadcast_packet(client, ...)`, `server.send_all_packet(..., pred=...)`.
  IC and backgrounds go through `client.send_ms(packet, **extras)` and `client.send_bn(...)`.
* **KFO packets.** Headers outside the AO2 spec (TT, MM, GM, TOD, CU, SD, LP, JSN, timers, ...)
  are registered in `server/network/packets.py`. MS colours are unbound, as in 2.8+ clients: raw
  indices pass through instead of being clamped to the theme palette.
* **Fanta is spec-only.** Fanta frames use the official AO2 shapes and slots. KFO-only data (MS
  `third_charid`/`video`, BN `overlay`/`mode`, PU update types 4 to 7, names-only SC, inline custom
  objections) travels only in JSON, as `$extras` or widened fields. Inbound KFO Fanta from legacy
  clients is still decoded and translated, so old clients keep working and can talk to JSON clients;
  they just stop receiving KFO-only features.
* **Wire conformance.** `tests/conformance/vectors.json` pins the golden FantaCode and JSON bytes of
  every packet the server can emit; `tests/test_wire_conformance.py` decodes them back and fails if a
  newly emitted header has no vector. Regenerate vectors only for an intentional protocol change:

## Updating the server

When you pull an update, run the dependency install again so new libraries
(such as `aolib`) reach the virtual environment:

```bash
git pull
./venv/bin/pip install -r requirements.txt
```

(On Windows: `venv\Scripts\pip install -r requirements.txt`.) The start
scripts (`start-unix.sh` / `start-windows.bat`) also refresh the
dependencies automatically when `requirements.txt` changes.

## Protocol library (aolib)

The server speaks the AO2 wire through **aolib**, pinned in
`requirements.txt` (`aolib==2.6.8`), and every custom packet the server
sends is registered through aolib's packet registry — see
[docs/custom_packets.md](docs/custom_packets.md).

The C++ counterpart, **aolib-cpp**, ships in the same repository and can be
used from CMake right now, two ways — both CI-verified:

**Option A — point CMake straight at GitHub (zero setup):**

```cmake
include(FetchContent)
FetchContent_Declare(aolib
    URL https://github.com/AO-Underground/aolib/archive/refs/tags/v2.6.8.tar.gz
    SOURCE_SUBDIR cpp)
FetchContent_MakeAvailable(aolib)
target_link_libraries(your_app PRIVATE aolib-cpp)
```

**Option B — install it like a real CMake package:**

```sh
cmake -S cpp -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
cmake --install build --prefix /wherever
```

```cmake
find_package(aolib CONFIG REQUIRED)
target_link_libraries(your_app PRIVATE aolib::aolib)
```

  `python scripts/generate_wire_vectors.py`.
* **Demo scripts** still pass positional packet slots (`MS#...#%`) because their authors write raw
  frames; `packets.from_positional` is the only surviving positional parser and is confined to that
  path.

## Pro Tips

* To keep the server running even if your login shell is closed, use a multiplexer, such as screen or tmux.
* For more info about available command, see [Commands](https://killing-fever-online.github.io/KFO-Server/auto/commands/). You may also use the /help command on the server.
* For more info about Python virtual environments, refer to ["Creating Virtual Environments"](https://docs.python.org/3/library/venv.html#creating-virtual-environments)
* In order to join your server, it has to be accessible to the public internet. You might need to forward the ports in config.yaml to make this work.
* If you can't portforward, you may want to check out [ngrok](https://ngrok.com/). It's a service that allows you to expose your local server to the internet. It's free, but you can also pay for a subscription to get more features.

## License

This server is licensed under the AGPLv3 license. In short, if you use a modified version of tsuserver3, you *must* distribute its source licensed under the AGPLv3 as well, and notify your users where the modified source may be found. The main difference between the AGPL and the GPL is that for the AGPL, network use counts as distribution. If you do not accept these terms, you should use [serverD](https://github.com/Attorney-Online-Engineering-Task-Force/serverD), which uses GPL rather than AGPL.

See the [LICENSE](LICENSE.md) file for more information.

## Disclaimer
KFO-Server codebase accepts the use of LLMs (Large Language Models such as Claude Code, ChatGPT, Deepseek etc.) and tool assistance in certain parts of development.

### What is acceptable use of AI for maintainers?

* Boilerplate code
* Code cleanup, bug fixing, debugging
* Syntax error fixes
* Minor LLM assistance to understanding the codebase (prefer asking active maintainers however)
* Technical documentation with human oversight
* First-pass automated tests and Tooling
* CI/CD

### What is NOT an acceptable use of AI for maintainers?

* Automated AI agents making pull requests without human oversight
* Automated AI Pull Request descriptions, discussions and comments unless explictly only used for language translation into English for non-native speakers
* Any form of Generative AI, included but not limited to Art, Music, Video, Logos
* User-facing documentation entirely copywritten by LLMs beyond the first draft
* Any API calls to cloud-based AI for any purpose, including but not limited to user-facing text generation (for example AI Dungeon)

By using automation in code you take full responsibility for the code written by your tooling assistants. The lead maintainers take full responsibility to review your code, if it does as advertiesed, and reserves the right to reject your contributions should it be determined you have no knowledge or understanding of how your code actually works, or if it works at all.

### What is my personal stance on AI?

While the world is being set on fire by atrocious business practices, idiotic investors throwing large sums of money into something they don't understand, and the general complete lack of profitability in the AI business world, I've come to see that Large Language Models themselves are at least a decent auto-correct tool that can be effective at saving time on tedious tasks. I am a staunch believer in local-first models that are capable of running on as little as 6 GB of VRAM and 16 GB of RAM and would generally prefer using them. I have not paid a single dime to use AI and will always prefer using only free tools for as long as they're available, and if not, local-first open source models that only utilize exactly the amount of hardware I give them and nothing else.

Coding assistance/automation in coding has always been a thing in the forms of programming languages, debuggers, autocomplete, etc. so an LLM that can automate tedious, repetitive and uncreative tasks such as boilerplate code is something I find acceptable. It is also impossible to tell the difference between human-made and ai-generated boilerplate code if it is competently made. However you should also never let AI drive your creative deicisions in code and you should at least be the architect and understand what you're actually using these for.

LLMs will never achieve human-level intelligence, and I wish instead of trying to create "jack-of-all-trades" square peg into a round hole money-guzzling environmentaly disasterous torment nexus machines the corporations would instead prioritize on making user-accessible, local and offline models that can be used like you would use any other normal program.

When it comes to Generative AI, I believe it is a complete and utter waste of time. It fundamentally cannot be "creative", and it will never come close to what it means to have that human touch in art. Generative AI images, videos, deepfakes and music have all been absolute slop and garbage with no exceptions. Please, treat yourself with more self-respect than using the slop-generators that completely remove humanity from something that should fundamentally stay human.
