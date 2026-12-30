# AzerothCore MCP Server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server that gives AI assistants like Claude read-only access to an [AzerothCore](https://github.com/azerothcore/azerothcore-wotlk) server: its databases, DBC files, map files and source code. It helps with creature scripts, SmartAI, quests, conditions, spell procs and waypoints.

This is a fork of [azerothcore/azerothMCP](https://github.com/azerothcore/azerothMCP).

- **Fast**: database connections stay open and all spells are loaded at startup, so most lookups take a few milliseconds.
- **Short answers**: tools return the essential fields by default, `full=True` returns all of them.
- **Safe by default**: the database session itself is read-only, and tools that run code or GM commands are off until you enable them.

## Features

### Database Tools
- **query_database** - Run SQL against the world, characters or auth database. Shows the first 100 rows, `max_rows` changes that
- **get_table_schema** - Retrieve table structure/column definitions
- **list_tables** - List tables, optionally only names that contain a text

### Creature/NPC Tools
- **get_creature_template** - Get creature data (compacted by default, use `full=True` for all fields). `scripts=True` adds its SmartAI scripts
- **search_creatures** - Search creatures by name pattern

### SmartAI Tools
- **get_smart_scripts** - Retrieve SmartAI scripts (compacted by default, `full=True` returns all fields and a generated comment for every row)
- **explain_smart_script** - Get documentation for event/action/target types, `list_all='event'` lists all of them
- **trace_script_chain** - Show the SmartAI execution flow with links and all timed action lists it can start
- **get_smartai_source** - Get actual C++ implementation from SmartScript.cpp for any event/action/target type
- **generate_sai_comments** - Generate comments for new script rows before inserting them

### Spell Tools
They use the spells as the server does: `Spell.dbc` together with the `spell_dbc` table.
- **get_spell** - Everything about one spell: effects, school, family, procs with their `spell_proc` settings, and possible problems in them
- **search_spells** - Search by name, family, proc flags, attributes, family mask, school or aura. `custom_only=True` shows only spells from the `spell_dbc` table, `statistics=True` counts the matches per family and proc flag
- **get_spell_names** - Names of one or more spells, and the Keira3 names where they differ
- **search_spell_procs** - Search the `spell_proc` table
- **explain_proc_flags** - Decode the proc bitmasks. Without a value it lists all flags and the fields of the table

### DBC Tools
Read all 246 `.dbc` files of the 3.3.5a client from `DBC_PATH`, with column names. Rows in the `*_dbc` tables of the world database replace the rows of the files, as they do on the server. Lists end at their last value that is not 0 or empty. Turn all DBC tools off with `ENABLE_DBC_PARSER=false`.
- **list_dbc_tables** - List the files, or the columns of one file
- **get_dbc_row** - Get one row by ID, and what the database changed in it
- **search_dbc** - Search by text and by column values, for example `MapID=571, MinLevel>=60`, or `ID=133|116|686` for several numbers at once

The column definitions come from [GoDBC Editor](https://github.com/Stefan2102/godbc-editor).

### Source Code Tools (Optional - Disabled by Default)
- **search_azerothcore_source** - Search the C++ source code with a regular expression
- **read_source_file** - Read specific source files from AzerothCore
- Enable with `ENABLE_SOURCE_CODE=true` in .env

### Wiki/Documentation Tools (Optional - Disabled by Default)
- **search_wiki** - Search AzerothCore wiki documentation
- **read_wiki_page** - Read specific wiki pages
- Enable with `ENABLE_WIKI=true` in .env

### Additional Entity Tools
- **get_gameobject_template** / **search_gameobjects** - GameObject lookup (compacted by default)
- **get_quest_template** / **search_quests** - Quest lookup (compacted by default)
- **diagnose_quest** - Quest givers (also items and game events), enders, requirements, chain, breadcrumbs and conditions, with a list of issues and fix hints
- **get_item_template** / **search_items** - Item lookup (compacted by default)

### Conditions Tools
- **get_conditions** - Get conditions for a specific source (loot, gossip, quest, SmartAI, vendor, etc.)
- **explain_condition** - Get documentation for condition source types and condition types, `list_all='source'` or `'condition'` lists all of them
- **diagnose_conditions** - Find conditions that point to missing items, quests, spells, creatures, gameobjects or reference templates
- **search_conditions** - Search for conditions by type or value

### Waypoint Tools
- **get_waypoint_path** - Get waypoint path data (compacted by default)
- **get_creature_waypoints** - Get all waypoint paths for a creature entry (compacted)
- **search_waypoint_paths** - Find waypoint paths in the database
- **visualize_waypoints** - Generate 2D PNG visualization of waypoints on terrain
- **visualize_waypoints_3d** - Generate interactive 3D visualization with terrain (HTML file to open in a browser)
- The two pictures need `ENABLE_VISUALIZATION=true` and `MAPS_PATH` in .env

### Ghost Actor Tools (Optional - Disabled by Default)
- **visualize_ghost_system** / **visualize_ghost_system_real** - 3D page of the map cells and ghost creatures, with sample data or with spawns from the database
- Enable with `ENABLE_GHOST_ACTOR=true` in .env

### Sandbox Tools (Optional - Disabled by Default)
- **execute_investigation** - Run a short Python script that combines many read-only queries in one call
- **list_sandbox_functions** - List the functions such a script can use
- Enable with `ENABLE_SANDBOX=true` in .env. The script runs inside the server process. The checks stop accidents, they are no protection against an attacker

### Tool List (Optional - Disabled by Default)
- **list_tool_categories** / **list_tools_in_category** / **search_tools** - Find the right tool, for AI apps that cannot search tools themselves
- Enable with `ENABLE_TOOL_LIST=true` in .env

### SOAP / Worldserver Command Tools (Optional - Disabled by Default)
Enable with `SOAP_ENABLED=true`, see [SOAP Setup](#soap-setup-optional).
- **soap_execute_command** - Execute any GM command on a running worldserver via SOAP
- **soap_server_info** - Get server uptime, player count, and version info
- **soap_reload_table** - Hot-reload database tables without server restart
- **soap_check_connection** - Test SOAP connectivity and authentication

### Packet Parser Tools (Optional - Disabled by Default)
Read files that [WowPacketParser](https://github.com/TrinityCore/WowPacketParser) created from sniffs. Enable with `ENABLE_PACKET_PARSER=true` in .env.

**Navigation:**
- **list_packet_types** - List all opcodes in a parsed file with counts
- **search_packets** - Find packets by opcode, entry ID, content, or packet range
- **get_packet_by_number** - Get a specific packet by number
- **get_packets_around** - Get context around a packet (packets before/after)

**Structured Extraction:**
- **extract_creature_queries** - Extract creature template data from SMSG_QUERY_CREATURE_RESPONSE
- **extract_gameobject_queries** - Extract gameobject data from SMSG_QUERY_GAMEOBJECT_RESPONSE
- **extract_quest_queries** - Extract quest info from SMSG_QUERY_QUEST_INFO_RESPONSE
- **extract_monster_moves** - Extract movement/waypoint data from SMSG_ON_MONSTER_MOVE
- **extract_chat_messages** - Extract NPC says/yells/emotes from SMSG_CHAT
- **extract_spell_casts** - Extract spell cast data from SMSG_SPELL_GO
- **extract_emotes** - Extract emote animations from SMSG_EMOTE

**Advanced:**
- **parse_pkt_targeted** - Run WowPacketParser on a .pkt file with filters (opcode, entry, packet limit)

### Renamed Tools
Tools with overlapping jobs were merged. Everything the old ones returned is still there:

| Old tool | Now |
|---|---|
| `get_spell_from_dbc`, `get_spell_dbc_proc_info`, `get_spell_proc`, `compare_spell_dbc_vs_proc`, `diagnose_spell_proc` | `get_spell` |
| `get_spell_name`, `lookup_spell_names`, `get_spell_name_dbc`, `batch_lookup_spell_names_dbc` | `get_spell_names` |
| `search_spells_dbc`, `search_spells_by_proc_flags`, `search_spells_by_attribute`, `search_spells_by_family_mask`, `search_spells_by_aura_type` | `search_spells` |
| `search_spells` (only the `spell_dbc` table) | `search_spells` with `custom_only=True` |
| `get_dbc_stats` | `search_spells` with `statistics=True` |
| `list_proc_flag_types`, `get_spell_proc_schema` | `explain_proc_flags` without a value |
| `list_smart_event_types`, `list_smart_action_types`, `list_smart_target_types` | `explain_smart_script` with `list_all` |
| `generate_sai_comments` (rows in the database) | `get_smart_scripts` with `full=True` |
| `generate_comment_for_script`, `generate_comments_for_scripts_batch` | `generate_sai_comments` |
| `list_condition_types`, `list_condition_source_types` | `explain_condition` with `list_all` |
| `get_creature_with_scripts` | `get_creature_template` with `scripts=True` |

## Requirements

- Python 3.11+
- MySQL with AzerothCore databases
- (Optional) Local copy of [AzerothCore wiki](https://github.com/azerothcore/wiki)

## Installation

1. Clone the repository with its submodule. Keira3 contains the spell names; without it, names come from `Spell.dbc`:
```bash
git clone --recursive --shallow-submodules https://github.com/Stefan2102/azerothMCP.git
cd azerothMCP
```

If you already cloned without `--recursive`:
```bash
git submodule update --init --depth 1
```

2. Create a virtual environment and install the dependencies.

Linux and macOS (Debian and Ubuntu first need `sudo apt install python3-venv`):
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):
```powershell
py -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

3. Edit `.env`. At least the database settings have to match your server. The most important ones:

| Setting | Meaning |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` | MySQL connection |
| `DB_WORLD`, `DB_CHARACTERS`, `DB_AUTH` | Database names |
| `READ_ONLY` | `true` by default, see [Security](#security) |
| `DBC_PATH` | Folder with the `.dbc` files |
| `MAPS_PATH` | Folder with the server's `.map` files, for terrain heights |
| `AZEROTHCORE_SRC_PATH` | AzerothCore source, for `get_smartai_source` and the source code tools |
| `ENABLE_...` | Optional tools, each one is explained in `.env.example` |
| `MCP_HOST`, `MCP_PORT` | Address of this server, `localhost:8080` by default |
| `API_KEY` | Clients must send this key, see [Security](#security) |

## Project Structure

```
azerothMCP/
├── main.py                      # Entry point
├── azerothmcp/                  # Main package
│   ├── __main__.py              # Runs a tool from the command line
│   ├── config.py                # Settings from .env
│   ├── db.py                    # Database connections and queries
│   ├── auth.py                  # API key check
│   ├── logging.py               # Log of the tool calls
│   ├── dbc_file.py              # Reader for all .dbc files
│   ├── dbc_overrides.py         # Rows of the *_dbc database tables
│   ├── spells.py                # All spells in memory, from Spell.dbc and spell_dbc
│   ├── spell_proc.py            # Lookup in the spell_proc table
│   ├── sai_comment_generator.py # SmartAI comments, same rules as Keira3
│   ├── soap_client.py           # SOAP client for worldserver
│   ├── map_parser.py            # .map file format (terrain heights)
│   ├── waypoint_viz.py          # Pictures of waypoint paths
│   ├── output_files.py          # Files that tools write
│   ├── safe_path.py             # Keeps file tools inside their folder
│   ├── data/                    # Names of SmartAI, condition and proc types, DBC columns
│   └── tools/                   # MCP tools, one file per category
└── Keira3/                      # Submodule (spell names)
```

## Usage

### Running the Server

With the virtual environment active:

```bash
python main.py
```

The server runs on `http://localhost:8080/mcp` (Streamable HTTP) and `http://localhost:8080/sse` (SSE). Both have the same tools, use the one that your client supports.

### Connecting with Claude Code

```bash
claude mcp add --transport http --scope user azerothcore http://localhost:8080/mcp
```

With an `API_KEY`, add `--header "Authorization: Bearer <your_api_key>"` at the end.

### Connecting with Codex

```bash
codex mcp add azerothcore --url http://localhost:8080/mcp
```

### Connecting with Claude Desktop

Claude Desktop starts its servers itself, so it needs [mcp-remote](https://github.com/geelen/mcp-remote) (Node.js) as a bridge. Add to `claude_desktop_config.json`:

- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Linux:** `~/.config/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "azerothcore": {
      "command": "npx",
      "args": ["mcp-remote", "http://localhost:8080/sse", "--allow-http"]
    }
  }
}
```

Then restart Claude Desktop.

### Example Prompts

Once connected, you can ask things like:

- "What scripts does Hogger (entry 448) have?"
- "Show me the creature_template schema"
- "Search for creatures named 'Defias'"
- "Explain SmartAI event type 4"
- "Trace the script chain for creature 1234"
- "Diagnose quest 176"
- "Generate comments for this SmartAI script"
- "What spell is ID 17364?"

## Command Line

Every tool also runs by hand, without an AI and without the server. With the virtual environment active, in the folder of this project:

```bash
python -m azerothmcp get_spell spell_id=133
python -m azerothmcp search_spells name=fireball limit=5
python -m azerothmcp get_dbc_row table=AreaTable row_id=65
```

`python -m azerothmcp` lists all tools, and `--help` after a tool name shows its options. This replaces `spell_dbc_parser.py`, which could only read `Spell.dbc`.

## Wiki Setup (Optional)

To enable wiki search functionality, clone the AzerothCore wiki:

```bash
cd ~
git clone https://github.com/azerothcore/wiki.git
```

The server will search markdown files in `~/wiki/docs` by default. Update `WIKI_PATH` in your `.env` if your wiki is in a different location.

## SOAP Setup (Optional)

SOAP allows executing GM commands on a running worldserver. This enables live server management like reloading tables after database changes, checking server status, or managing accounts.

### 1. Enable SOAP in worldserver.conf

```conf
SOAP.Enabled = 1
SOAP.IP = "127.0.0.1"
SOAP.Port = 7878
```

### 2. Configure Environment Variables

The account must have administrator privileges (SEC_ADMINISTRATOR, gmlevel 3+):

```env
SOAP_ENABLED=true
SOAP_HOST=127.0.0.1
SOAP_PORT=7878
SOAP_USERNAME=your_admin_account
SOAP_PASSWORD=your_account_password
```

### Example SOAP Commands

Once configured, you can use prompts like:

- "Check if the worldserver is running"
- "Reload the creature_template table"
- "Get server info"
- "Execute command: lookup creature hogger"

## Security

By default the server is **read-only**: only `SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN` and `WITH` queries are accepted, only one statement per call, and the database session itself refuses changes. For stronger protection, use a MySQL user that only has the `SELECT` right.

To allow INSERT, UPDATE and DELETE:

```env
READ_ONLY=false
```

**Warning:** With write access the AI can change or delete your data. Make backups first.

GM commands over SOAP are a separate setting. They can change a running server even when `READ_ONLY=true`.

The server only accepts connections from your own computer. If you change `MCP_HOST` to reach it from other computers, set a strong `API_KEY`. Clients then have to send `Authorization: Bearer <your_api_key>`. The connection is not encrypted, so use it only in a network you trust or behind an HTTPS proxy.

## License

GNU GPL v2 - See [LICENSE](LICENSE)

## Related Projects

- [AzerothCore](https://github.com/azerothcore/azerothcore-wotlk) - Open source WoW emulator
- [Keira3](https://github.com/azerothcore/Keira3) - Database editor for AzerothCore (spell database used for comment generation)
- [Model Context Protocol](https://modelcontextprotocol.io/) - Open protocol for AI context sharing
