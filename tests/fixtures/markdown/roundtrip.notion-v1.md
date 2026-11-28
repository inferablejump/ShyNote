# Round-trip fixture
First paragraph with a comparison: latency \>= 3 cycles and size \< 4 KiB.
Second paragraph after a blank line, with *italic*, **bold**, and `inline code`.
**Reg details:** plain bold label followed by text.
**Reg ****`mstatus`**** details:** bold span containing inline code.
A paragraph with a soft<br>line break, ***bold italic***, ~~struck~~, and [a ](https://example.com/a_b)[**bold**](https://example.com/a_b)[ link](https://example.com/a_b).
Escapes: \*literal stars\*, snake_case_name, a \| b, \$5, \[WIP\], \<div\> literal, x\<y.
## Table
<table header-row="true">
<tr>
<td>Field</td>
<td>Width</td>
<td>Notes</td>
</tr>
<tr>
<td>`opcode`</td>
<td>7</td>
<td>Low bits</td>
</tr>
<tr>
<td>rd</td>
<td>5</td>
<td>Destination \>= x1</td>
</tr>
<tr>
<td>`a | b`</td>
<td>0</td>
<td>Pipe in code</td>
</tr>
</table>
## Lists
- Top-level item<br>continued on a second line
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
```plain text
unlabeled fence
```
Final paragraph.