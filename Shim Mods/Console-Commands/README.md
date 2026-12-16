# Console Commands (EU4 binary shim)

Standalone shim for EU4 v1.37.5.0 (Linux). It adds console commands by
replacing unused entries in the engine's command table.

## Commands

- `change_culture <culture> [tag]` or `change_culture <province_id> <culture>`
- `adm_tech <level> [tag]`
- `dip_tech <level> [tag]`
- `mil_tech <level> [tag]`
- `change_government <type> [tag]`
- `free_country [tag]`
- `make_emperor [tag]`
- `make_eoc [tag]`
- `set_papal_controller [tag]`

## Build and load

```sh
cd shim && ./build.sh
```

Load with `LD_PRELOAD`:

```sh
LD_PRELOAD="$HOME/libconsole_commands.so" ./eu4
```

The `.so` must live at a path without spaces. Addresses in
`shim/console_commands.cpp` are for EU4 v1.37.5.0. Re-derive them if the game
updates. Logs go to stderr and `~/console_commands.log`.
