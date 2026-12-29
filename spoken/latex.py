"""Makes PDF files with LaTeX: payment receipts, honorarium papers and the certificates of the old workshops.

Every PDF is made in its own temporary folder, so nothing is written into the folders of the site, two people with
the same name never get each other's file, and no user text reaches a shell. Texts that people typed go through
tex_escape(), otherwise they could contain LaTeX commands.
"""
import logging
import os
import re
import subprocess
import tempfile

logger = logging.getLogger('creation.latex')

_SPECIAL = {
    '\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '$': r'\$', '&': r'\&', '#': r'\#', '%': r'\%', '_': r'\_',
    '~': r'\textasciitilde{}', '^': r'\textasciicircum{}',
}


def tex_escape(text):
    """Text as it may stand in a LaTeX file. Characters that were escaped before (\\& and so on) stay as they are."""
    if text is None:
        return ''
    return re.sub(r'\\([&%$#_{}])|[\\{}$&#%_~^]', lambda m: '\\' + m.group(1) if m.group(1) else _SPECIAL[m.group()], str(text))


def make_pdf(folder, tex, shell_escape=False, timeout=60):
    """Runs pdflatex on the text and returns the PDF as bytes, or None if there is none.

    Some of the old templates contain small LaTeX errors and give a good PDF all the same: errors are only written to the log.

    folder: the folder with the template, its style files are found from there and pictures as ../images/...
    shell_escape: only for templates that draw QR codes with PSTricks (they start latex, dvips and ps2pdf themselves).
    """
    folder = os.path.abspath(folder)
    with tempfile.TemporaryDirectory(prefix='spoken-pdf-') as top:
        work = os.path.join(top, 'work')
        os.mkdir(work)
        images = os.path.join(os.path.dirname(folder), 'images')
        if os.path.isdir(images):
            os.symlink(images, os.path.join(top, 'images'))
        with open(os.path.join(work, 'document.tex'), 'w', encoding='utf-8') as f:
            f.write(tex)
        env = {
            'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': top, 'LANG': 'C.UTF-8', 'TMPDIR': top,
            'TEXINPUTS': '.:%s:' % folder, 'TEXMFVAR': os.path.join(top, 'texmf-var'),
        }
        command = ['pdflatex', '-interaction=nonstopmode',
                   '-shell-escape' if shell_escape else '-no-shell-escape', 'document.tex']
        try:
            result = subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=timeout, start_new_session=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            logger.error('pdflatex: %s', e)
            return None
        try:
            with open(os.path.join(work, 'document.pdf'), 'rb') as f:
                pdf = f.read()
        except OSError:
            pdf = b''
        if result.returncode != 0 or not pdf:
            lines = [line for line in result.stdout.decode('utf-8', 'replace').splitlines() if line.startswith('!')]
            logger.log(logging.WARNING if pdf else logging.ERROR, 'pdflatex, %s: %s, errors: %s', os.path.basename(folder),
                       'PDF made' if pdf else 'no PDF', ' / '.join(lines[:3]))
        return pdf or None
