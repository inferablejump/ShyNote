# Round-trip fixture

First paragraph with a comparison: latency >= 3 cycles and size < 4 KiB.

Second paragraph after a blank line, with *italic*, **bold**, and `inline code`.

**Reg details:** plain bold label followed by text.

**Reg `mstatus` details:** bold span containing inline code.

A paragraph with a soft
line break, ***bold italic***, ~~struck~~, and [a **bold** link](https://example.com/a_b).

Escapes: \*literal stars\*, snake_case_name, a | b, $5, [WIP], \<div> literal, x<y.

## Table

| Field | Width | Notes |
| --- | --- | --- |
| `opcode` | 7 | Low bits |
| rd | 5 | Destination >= x1 |
| `a \| b` | 0 | Pipe in code |

## Lists

- Top-level item
  continued on a second line
  - Nested item
    - Deeper item
- Second top-level item

1. First step
2. Second step
   - Nested bullet under a step

- [ ] Open task
- [x] Done task

- Loose item

  Child paragraph of the loose item.

- Another loose item

> A quoted line.

## Code

```python
if a >= b:
    print("a | b")
```

```
unlabeled fence
```

Final paragraph.
