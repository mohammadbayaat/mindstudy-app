import html
import re

def md_lite(text: str) -> str:
    out: list[str] = []
    in_list = False

    for raw_line in (text or "").splitlines():
        line = html.escape(raw_line.strip())

        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue

        if line.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h4>{line[3:]}</h4>")
        elif line.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{line[2:]}</h3>")
        elif re.match(r"^[-•*]\s+", line):
            if not in_list:
                out.append("<ul>")
                in_list = True
            item = re.sub(r"^[-•*]\s+", "", line)
            out.append(f"<li>{item}</li>")
        elif line.startswith("&gt; "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f'<blockquote>{line[5:]}</blockquote>')
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{line}</p>")

    if in_list:
        out.append("</ul>")
    return "\n".join(out)
