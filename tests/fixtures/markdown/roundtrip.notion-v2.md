# Round-trip fixture

First paragraph with a comparison: latency >= 3 cycles and size \< 4 KiB.

Second paragraph after a blank line, with <i>italic</i>, <b>bold</b>, and <code>inline code</code>.

<b>Reg details:</b> plain bold label followed by text.

<b>Reg </b><b><code>mstatus</code></b><b> details:</b> bold span containing inline code.

A paragraph with a soft<br />line break, <i><b>bold italic</b></i>, <s>struck</s>, and [a ](https://example.com/a_b)[<b>bold</b>](https://example.com/a_b)[ link](https://example.com/a_b).

Escapes: \*literal stars\*, snake\_case\_name, a \| b, \$5, \[WIP\], \<div> literal, x\<y.

## Table

| Field | Width | Notes |
| --- | --- | --- |
| <code>opcode</code> | 7 | Low bits |
| rd | 5 | Destination >= x1 |
| <code>a \| b</code> | 0 | Pipe in code |

## Lists

- Top-level item<br />continued on a second line
  - Nested item
    - Deeper item
- Second top-level item

1. First step
2. Second step
   - Nested bullet under a step

- [ ] Open task
- [x] Done task

- Loose item
  <p>
  Child paragraph of the loose item.
  </p>
- Another loose item

> A quoted line.

## Code

```py
if a >= b:
    print("a | b")
```

```txt
unlabeled fence
```

Final paragraph.