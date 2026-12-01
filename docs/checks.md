# Connectivity checks

All checks run per module on the Yosys-elaborated netlist. Each finding records: check type,
signal / instance / port name, module, severity, source file and line (from Yosys `src`
attributes), an explanation and a suggested action.

## A. Unconnected ports — warning

```verilog
and_gate U1 (.a(a), .b(), .y(temp));   // .b() explicitly open
or_gate  U2 (.a(t1), .y(z));           // b omitted
```

Fires when an **input** pin of a user-module instance has no connection. The message says
whether the pin was explicitly left open or omitted.

Not reported: pins tied to a constant (`.b(1'b0)`); output pins (an unused output is common;
it is listed as an *info* note `UNCONNECTED_OUTPUT`); pins of black-box modules (directions unknown).

## B. Potential undriven net — error

```verilog
wire temp;
assign y = temp;     // temp is read, nothing drives it
```

Fires when a signal bit is read (by an assign, an always-block, an instance input or a module
output port) but has no driver. Partially driven vectors are reported once with the undriven bit
range, e.g. `bits [7:4]`.

Not reported: signals connected to a black-box pin (the black box may drive them; the
`UNDEFINED_MODULE` note covers that); hidden Yosys temporaries.

## C. Multiple drivers — warning

```verilog
assign temp = a;
assign temp = b;
```

Fires when a signal bit has two or more drivers from different sources (two assigns, an assign
plus an instance output, two instance outputs, ...). The message names the sources.

Not reported: assignments to **disjoint bit ranges** of one vector (`y[3:0] = a; y[7:4] = b;`),
several assignments to the same register inside **one** always-block (that is one driver),
`inout` ports.

Why a warning and not an error: resolved nets and tri-state buses are legitimate in some
designs, and Yosys models them the same way. The report flags the condition for review.

## D. Unused signal — warning

```verilog
wire unused_signal;
```

Fires when a declared signal has neither a driver nor a load.

Not reported: ports (they are part of the interface even if unused inside); a signal that is
driven but never read (it has a driver, so it is not "unused" by this definition); hidden Yosys
temporaries.

## Notes (severity info)

| Note | Meaning |
|---|---|
| `UNDEFINED_MODULE` | an instance uses a module not present in the uploaded files; its pins cannot be checked |
| `UNCONNECTED_OUTPUT` | an instance output pin is left open |

## Cross-reference with Yosys `check`

The Yosys `check` pass runs as part of the script and its warnings are kept in
`Design.yosys_check` (shown in the Overview page, the Connectivity page and the HTML report).
It independently reports undriven wires ("used but has no driver") and conflicting drivers.
Agreement between the two is one of the correctness checks in `docs/verification.md`.
