#!/usr/bin/env python3
"""Manual xelatex PDF compilation for LaTeXTrans output.
Works around latexmk not being in BasicTeX.
Reads translation maps from output dir, reconstructs LaTeX, compiles with xelatex + xeCJK.
"""
import os, sys, json, shutil, subprocess

def main():
    if len(sys.argv) != 3:
        print("Usage: gen_pdf.py <tex_source_dir> <output_dir>")
        print("Example: gen_pdf.py 'tex source/1711.02508' outputs/ch_1711.02508")
        sys.exit(1)

    SRC = sys.argv[1]
    OUT = sys.argv[2]
    DEST = os.path.join(OUT, os.path.basename(SRC))
    TEXBIN = "/Library/TeX/texbin"

    def read_json(path):
        with open(path) as f:
            return json.load(f)

    sections = read_json(os.path.join(OUT, "sections_map.json"))
    captions = read_json(os.path.join(OUT, "captions_map.json"))
    envs = read_json(os.path.join(OUT, "envs_map.json"))
    newcommands = read_json(os.path.join(OUT, "newcommands_map.json"))
    inputs_data = read_json(os.path.join(OUT, "inputs_map.json"))

    # Merge sections
    tex = ""
    for s in sections:
        tex += s.get("trans_content", s.get("content", "")) + "\n"

    # Revert placeholders
    for collection in [envs, captions, newcommands]:
        for item in collection:
            ph = item.get("placeholder", "")
            trans = item.get("trans_content", item.get("content", ""))
            if ph and ph in tex:
                tex = tex.replace(ph, trans)

    # Inject CJK support for xelatex
    tex = tex.replace(
        '\\documentclass[12pt]{article}',
        '\\documentclass[12pt]{article}\n\\usepackage{xeCJK}\n\\setCJKmainfont{Songti SC}'
    )

    # Copy source tree
    if os.path.exists(DEST):
        shutil.rmtree(DEST)
    shutil.copytree(SRC, DEST)

    # Create a4wide stub (not in BasicTeX)
    stub = os.path.join(DEST, "a4wide.sty")
    with open(stub, 'w') as f:
        f.write(r"""\ProvidesPackage{a4wide}
\setlength{\paperwidth}{210mm}\setlength{\paperheight}{297mm}
\setlength{\textwidth}{160mm}\setlength{\textheight}{240mm}
\setlength{\oddsidemargin}{0mm}\setlength{\evensidemargin}{0mm}
\setlength{\topmargin}{-5mm}
\endinput
""")

    # Find and write main tex
    main_tex = None
    for root, dirs, files in os.walk(DEST):
        for f in files:
            if f.lower().endswith('.tex'):
                full = os.path.join(root, f)
                with open(full) as fh:
                    if '\\documentclass' in fh.read() or '\\begin{document}' in fh.read():
                        main_tex = full
                        break
        if main_tex:
            break
    if not main_tex:
        for root, dirs, files in os.walk(DEST):
            for f in files:
                if f.endswith('.tex'):
                    main_tex = os.path.join(root, f)
                    break
            if main_tex:
                break

    with open(main_tex, 'w') as fh:
        fh.write(tex)
    print(f"Wrote {len(tex)} chars to {main_tex}")

    # Update input files
    for inp in inputs_data:
        rel = inp.get("path", "")
        tgt = os.path.join(DEST, rel)
        if os.path.exists(tgt):
            with open(tgt) as f:
                orig = f.read()
            trans = inp.get("trans_content", inp.get("content", orig))
            if trans != orig:
                with open(tgt, 'w') as f:
                    f.write(trans)

    # Compile with xelatex
    cwd = os.path.dirname(main_tex)
    build_dir = os.path.join(cwd, "build_pdflatex")
    os.makedirs(build_dir, exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = f"{TEXBIN}:{env.get('PATH', '')}"
    tex_file = os.path.basename(main_tex)

    xelatex = os.path.join(TEXBIN, "xelatex")
    bibtex = os.path.join(TEXBIN, "bibtex")

    for run in range(3):
        subprocess.run([xelatex, "-interaction=nonstopmode", f"-output-directory={build_dir}", tex_file],
                       cwd=cwd, env=env)

    for aux in [f for f in os.listdir(build_dir) if f.endswith('.aux')]:
        subprocess.run([bibtex, os.path.join(build_dir, os.path.splitext(aux)[0])], cwd=cwd, env=env)

    for run in range(2):
        subprocess.run([xelatex, "-interaction=nonstopmode", f"-output-directory={build_dir}", tex_file],
                       cwd=cwd, env=env)

    pdfs = [f for f in os.listdir(build_dir) if f.endswith('.pdf')]
    if pdfs:
        dst = os.path.join(OUT, f"ch_{os.path.basename(SRC)}.pdf")
        shutil.copy(os.path.join(build_dir, pdfs[0]), dst)
        print(f"PDF: {dst}")
    else:
        print("Compilation failed — check build_pdflatex/*.log")
        sys.exit(1)

if __name__ == "__main__":
    main()
