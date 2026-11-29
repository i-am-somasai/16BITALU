#!/usr/bin/env python3
"""Generate clean SVG block diagram of the parameterized ALU architecture."""
from pathlib import Path

OUT_SVG = Path(__file__).resolve().parent.parent / "docs" / "block_diagram.svg"

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 620" font-family="DejaVu Sans, Arial, sans-serif">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#1f2937"/>
    </marker>
    <marker id="arrow-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#1d4ed8"/>
    </marker>
    <filter id="shadow" x="-3%" y="-3%" width="106%" height="106%">
      <feDropShadow dx="1" dy="2" stdDeviation="2" flood-opacity="0.12"/>
    </filter>
  </defs>

  <rect width="1120" height="620" fill="#f8fafc"/>
  <text x="560" y="34" text-anchor="middle" font-size="20" font-weight="bold" fill="#0f172a">
    Parameterized N-Bit ALU Architecture (WIDTH=8/16/24/32, PIPELINE=0/1, LOW_POWER=0/1)
  </text>

  <!-- Stage 0: Input Pins & Registers -->
  <rect x="28" y="80" width="150" height="390" rx="10" fill="#eff6ff" stroke="#3b82f6" stroke-width="2" filter="url(#shadow)"/>
  <text x="103" y="106" text-anchor="middle" font-size="14" font-weight="bold" fill="#1e3a8a">Input Stage</text>
  <rect x="44" y="124" width="118" height="230" rx="6" fill="#ffffff" stroke="#60a5fa" stroke-width="1.5"/>
  <text x="103" y="150" text-anchor="middle" font-size="12" font-weight="bold" fill="#1e40af">Input Regs</text>
  <text x="103" y="176" text-anchor="middle" font-size="11" fill="#334155">a_q [W-1:0]</text>
  <text x="103" y="202" text-anchor="middle" font-size="11" fill="#334155">b_q [W-1:0]</text>
  <text x="103" y="228" text-anchor="middle" font-size="11" fill="#334155">op_q [4:0]</text>
  <text x="103" y="254" text-anchor="middle" font-size="11" fill="#334155">cin_q</text>
  <line x1="54" y1="276" x2="152" y2="276" stroke="#cbd5e1" stroke-dasharray="4 3"/>
  <text x="103" y="302" text-anchor="middle" font-size="11" fill="#0f766e">valid_s1 (ungated)</text>
  <text x="103" y="326" text-anchor="middle" font-size="10" fill="#64748b">sync rst_n</text>

  <!-- ICG box -->
  <rect x="44" y="374" width="118" height="76" rx="6" fill="#ecfdf5" stroke="#10b981" stroke-width="1.5"/>
  <text x="103" y="398" text-anchor="middle" font-size="12" font-weight="bold" fill="#065f46">alu_icg (LP=1)</text>
  <text x="103" y="418" text-anchor="middle" font-size="10" fill="#047857">dlclkp_1 / latch+AND</text>
  <text x="103" y="435" text-anchor="middle" font-size="10" fill="#047857">en | ~rst_n | te</text>

  <!-- Operand Isolation -->
  <rect x="218" y="100" width="130" height="310" rx="10" fill="#fefce8" stroke="#eab308" stroke-width="2" filter="url(#shadow)"/>
  <text x="283" y="128" text-anchor="middle" font-size="13" font-weight="bold" fill="#854d0e">Operand</text>
  <text x="283" y="146" text-anchor="middle" font-size="13" font-weight="bold" fill="#854d0e">Isolation</text>
  <text x="283" y="170" text-anchor="middle" font-size="10" fill="#713f12">(LOW_POWER=1)</text>
  <rect x="232" y="190" width="102" height="44" rx="5" fill="#ffffff" stroke="#facc15"/>
  <text x="283" y="210" text-anchor="middle" font-size="10" font-weight="bold" fill="#713f12">Idle Clamp</text>
  <text x="283" y="225" text-anchor="middle" font-size="9" fill="#854d0e">!valid_s1 -&gt; 0</text>
  <rect x="232" y="250" width="102" height="44" rx="5" fill="#ffffff" stroke="#facc15"/>
  <text x="283" y="270" text-anchor="middle" font-size="10" font-weight="bold" fill="#713f12">Adder Gate</text>
  <text x="283" y="285" text-anchor="middle" font-size="9" fill="#854d0e">!is_adder_op -&gt; 0</text>
  <rect x="232" y="310" width="102" height="44" rx="5" fill="#ffffff" stroke="#facc15"/>
  <text x="283" y="330" text-anchor="middle" font-size="10" font-weight="bold" fill="#713f12">Shifter / Mul Gate</text>
  <text x="283" y="345" text-anchor="middle" font-size="9" fill="#854d0e">op-aware clamp</text>

  <!-- Execution Units (Stage 1) -->
  <rect x="394" y="70" width="250" height="106" rx="8" fill="#ffffff" stroke="#0284c7" stroke-width="2" filter="url(#shadow)"/>
  <text x="519" y="94" text-anchor="middle" font-size="13" font-weight="bold" fill="#0369a1">adder_unit (5 Archs)</text>
  <text x="519" y="114" text-anchor="middle" font-size="11" fill="#334155">0:Ripple | 1:2-Lvl CLA | 2:Carry-Select</text>
  <text x="519" y="132" text-anchor="middle" font-size="11" fill="#334155">3:Kogge-Stone | 4:Brent-Kung</text>
  <text x="519" y="152" text-anchor="middle" font-size="10" fill="#0284c7">ADD, SUB, ADC, SBC, INC, DEC, NEG, CMP</text>
  <text x="519" y="166" text-anchor="middle" font-size="9" fill="#64748b">(Split W/2 low + W/2 high when PIPELINE=1)</text>

  <rect x="394" y="192" width="250" height="98" rx="8" fill="#ffffff" stroke="#7c3aed" stroke-width="2" filter="url(#shadow)"/>
  <text x="519" y="216" text-anchor="middle" font-size="13" font-weight="bold" fill="#5b21b6">mul_unit (4 Modes)</text>
  <text x="519" y="236" text-anchor="middle" font-size="11" fill="#334155">0:None | 1:Baugh-Wooley Array</text>
  <text x="519" y="254" text-anchor="middle" font-size="11" fill="#334155">2:Wallace CSA | 3:Radix-4 Booth</text>
  <text x="519" y="274" text-anchor="middle" font-size="10" fill="#6d28d9">MUL, MULS -&gt; (sum_vec, carry_vec) / 2W prod</text>

  <rect x="394" y="306" width="250" height="74" rx="8" fill="#ffffff" stroke="#0d9488" stroke-width="2" filter="url(#shadow)"/>
  <text x="519" y="328" text-anchor="middle" font-size="13" font-weight="bold" fill="#115e59">alu_barrel_shifter</text>
  <text x="519" y="348" text-anchor="middle" font-size="11" fill="#334155">Log2(W) Mux Stages + shift_carry</text>
  <text x="519" y="366" text-anchor="middle" font-size="10" fill="#0f766e">SLL, SRL, SRA, ROL, ROR (b&gt;=W safe)</text>

  <rect x="394" y="396" width="250" height="74" rx="8" fill="#ffffff" stroke="#ea580c" stroke-width="2" filter="url(#shadow)"/>
  <text x="519" y="418" text-anchor="middle" font-size="13" font-weight="bold" fill="#9a3412">Logic &amp; Min/Max Unit</text>
  <text x="519" y="438" text-anchor="middle" font-size="11" fill="#334155">AND, OR, XOR, NOT, NAND, NOR, XNOR</text>
  <text x="519" y="456" text-anchor="middle" font-size="10" fill="#c2410c">PASSB, MINU, MAXU, MINS, MAXS</text>

  <!-- Optional Pipeline Stage Boundary -->
  <rect x="684" y="80" width="90" height="390" rx="8" fill="#f3e8ff" stroke="#9333ea" stroke-width="2" stroke-dasharray="6 4"/>
  <text x="729" y="114" text-anchor="middle" font-size="12" font-weight="bold" fill="#6b21a8">pipe_reg</text>
  <text x="729" y="132" text-anchor="middle" font-size="10" fill="#7e22ce">(PIPELINE=1)</text>
  <text x="729" y="180" text-anchor="middle" font-size="10" fill="#4c1d95">lo_sum_q</text>
  <text x="729" y="200" text-anchor="middle" font-size="10" fill="#4c1d95">lo_cout_q</text>
  <text x="729" y="236" text-anchor="middle" font-size="10" fill="#4c1d95">mul_sum_q</text>
  <text x="729" y="256" text-anchor="middle" font-size="10" fill="#4c1d95">mul_carry_q</text>
  <text x="729" y="286" text-anchor="middle" font-size="9" fill="#6b21a8">+ Stage 2:</text>
  <text x="729" y="302" text-anchor="middle" font-size="9" fill="#6b21a8">hi_adder</text>
  <text x="729" y="318" text-anchor="middle" font-size="9" fill="#6b21a8">+ mul CPA</text>
  <text x="729" y="360" text-anchor="middle" font-size="10" fill="#4c1d95">sh_y_q</text>
  <text x="729" y="428" text-anchor="middle" font-size="10" fill="#4c1d95">logic_y_q</text>

  <!-- Result Mux & Flags -->
  <rect x="810" y="140" width="130" height="270" rx="10" fill="#fff7ed" stroke="#f97316" stroke-width="2" filter="url(#shadow)"/>
  <text x="875" y="174" text-anchor="middle" font-size="13" font-weight="bold" fill="#9a3412">alu_result_mux</text>
  <text x="875" y="206" text-anchor="middle" font-size="11" fill="#334155">Result Select</text>
  <text x="875" y="228" text-anchor="middle" font-size="11" fill="#334155">Hi-Word Mux</text>
  <line x1="824" y1="252" x2="926" y2="252" stroke="#fed7aa"/>
  <text x="875" y="280" text-anchor="middle" font-size="12" font-weight="bold" fill="#9a3412">Flag Gen</text>
  <text x="875" y="304" text-anchor="middle" font-size="11" fill="#431407">Z (Zero)</text>
  <text x="875" y="324" text-anchor="middle" font-size="11" fill="#431407">N (Negative)</text>
  <text x="875" y="344" text-anchor="middle" font-size="11" fill="#431407">C (Carry/~Bor)</text>
  <text x="875" y="364" text-anchor="middle" font-size="11" fill="#431407">V (Overflow)</text>
  <text x="875" y="384" text-anchor="middle" font-size="11" fill="#431407">P (Even Par)</text>

  <!-- Output Stage -->
  <rect x="974" y="130" width="120" height="290" rx="10" fill="#eff6ff" stroke="#3b82f6" stroke-width="2" filter="url(#shadow)"/>
  <text x="1034" y="160" text-anchor="middle" font-size="13" font-weight="bold" fill="#1e3a8a">Output Regs</text>
  <text x="1034" y="200" text-anchor="middle" font-size="11" fill="#1e40af">result [W-1:0]</text>
  <text x="1034" y="236" text-anchor="middle" font-size="11" fill="#1e40af">result_hi [W-1:0]</text>
  <text x="1034" y="272" text-anchor="middle" font-size="11" fill="#1e40af">flags [4:0]</text>
  <line x1="988" y1="296" x2="1080" y2="296" stroke="#cbd5e1" stroke-dasharray="4 3"/>
  <text x="1034" y="324" text-anchor="middle" font-size="11" fill="#0f766e">valid_out</text>
  <text x="1034" y="364" text-anchor="middle" font-size="10" fill="#065f46">gclk_out (LP=1)</text>

  <!-- Connections -->
  <line x1="178" y1="240" x2="216" y2="240" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="348" y1="122" x2="392" y2="122" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="348" y1="240" x2="392" y2="240" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="348" y1="342" x2="392" y2="342" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="348" y1="432" x2="392" y2="432" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>

  <line x1="644" y1="122" x2="682" y2="122" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="644" y1="240" x2="682" y2="240" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="644" y1="342" x2="682" y2="342" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="644" y1="432" x2="682" y2="432" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>

  <line x1="774" y1="270" x2="808" y2="270" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>
  <line x1="940" y1="270" x2="972" y2="270" stroke="#1f2937" stroke-width="2" marker-end="url(#arrow)"/>

  <!-- Clock / Gating Bottom Banner -->
  <rect x="28" y="505" width="1066" height="86" rx="8" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1.5"/>
  <text x="50" y="532" font-size="12" font-weight="bold" fill="#0f172a">Clocking &amp; Control Summary:</text>
  <text x="50" y="554" font-size="11" fill="#334155">• PIPELINE=0: 2 cycles pin-to-pin (in_reg -&gt; comb -&gt; out_reg). PIPELINE=1: 3 cycles pin-to-pin (in_reg -&gt; pipe_reg -&gt; out_reg).</text>
  <text x="50" y="574" font-size="11" fill="#334155">• LOW_POWER=1: Separate ICG instances gate gclk_in, gclk_pipe, and gclk_out; unused adder/shifter/multiplier blocks clamped to zero.</text>
</svg>
"""

OUT_SVG.write_text(SVG, encoding="utf-8")
print(f"Generated {OUT_SVG}")
