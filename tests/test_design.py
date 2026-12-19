"""The dashboard must match docs/DESIGN.md (decisions #115 and #116).

DESIGN.md is the single source of truth for how the dashboard looks. These tests read the colour table from it
and check the stylesheet in flickrsync/ui/dashboard.css, as it is served inside the page: the tokens match, the dark theme has the same names,
and nothing outside the token block uses a colour, font size, radius or shadow that DESIGN.md does not list.
A failure means the app drifted from the design. Change the mockup and DESIGN.md first, then the app."""
import re
import unittest
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)

from flickrsync import server

ROOT = Path(__file__).resolve().parent.parent
DESIGN = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
HTML = server.assemble_page(ROOT / "flickrsync" / server.PAGE).decode("utf-8")  # the page the browser gets
CSS = re.search(r"<style>(.*?)</style>", HTML, re.S).group(1)

ALLOWED_RADIUS = {"0", "4px", "8px", "10px", "12px", "999px"}


def design_tokens():
    """{'--bg': '#F6F7F9', ...} from the 'Colour (light)' table."""
    section = DESIGN.split("### Colour (light)")[1].split("###")[0]
    out = {}
    for line in section.splitlines():
        m = re.match(r"\|\s*(`--[^|]+?)\s*\|\s*(`[^|]+?)\s*\|", line)
        if not m:
            continue
        names = re.findall(r"--[a-z0-9]+", m.group(1))
        values = re.findall(r"`([^`]+)`", m.group(2))
        assert len(names) == len(values), line
        out.update(zip(names, values))
    return out


def blocks():
    """(light variable block, dark variable block) as {name: value}."""
    light = re.search(r":root\s*\{\s*color-scheme:[^;]*;(.*?)\}\s*@media", CSS, re.S).group(1)
    dark = re.search(r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{(.*?)\}\s*\}", CSS, re.S).group(1)
    pick = lambda text: dict(re.findall(r"(--[a-z0-9]+)\s*:\s*([^;]+);", text))
    return pick(light), pick(dark)


def inline_styles():
    """Every inline style string: style: "..." in the page script and style="..." in the markup."""
    return re.findall(r'style: "([^"]*)"', HTML) + re.findall(r'style="([^"]*)"', HTML)


def norm(v):
    return re.sub(r"\s+", "", v).upper()


def rules_outside_tokens():
    """The stylesheet with both variable blocks removed."""
    text = re.sub(r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{.*?\}\s*\}", "", CSS, flags=re.S)
    return re.sub(r":root\s*\{.*?\}", "", text, flags=re.S)


class Tokens(unittest.TestCase):
    def test_design_table_was_read(self):
        self.assertGreaterEqual(len(design_tokens()), 25)

    def test_light_block_matches_the_table(self):
        light, _ = blocks()
        for name, value in design_tokens().items():
            self.assertIn(name, light, name + " is in DESIGN.md but not in the stylesheet")
            self.assertEqual(norm(light[name]), norm(value), name + " differs from DESIGN.md")

    def test_stylesheet_has_no_token_the_design_does_not_list(self):
        light, _ = blocks()
        self.assertEqual(sorted(set(light) - set(design_tokens())), [], "a variable in the stylesheet is not in DESIGN.md")

    def test_dark_block_has_the_same_names(self):
        light, dark = blocks()
        self.assertEqual(sorted(light), sorted(dark))

    def test_dark_theme_keeps_text_readable_on_the_blue_button(self):
        _, dark = blocks()
        self.assertEqual(norm(dark["--onfill"]), "#FFFFFF")
        self.assertEqual(norm(dark["--fill"]), "#2F6AE0")   # DESIGN.md, Dark theme


class NothingOffTheMenu(unittest.TestCase):
    def test_no_colour_literal_outside_the_token_block(self):
        body = rules_outside_tokens()
        self.assertEqual(re.findall(r"#[0-9A-Fa-f]{3,8}\b", body), [], "use a variable from DESIGN.md, not a colour")
        self.assertEqual(re.findall(r"\brgba?\(", body), [], "use a variable from DESIGN.md, not a colour")

    def test_no_colour_literal_in_inline_styles(self):
        for style in inline_styles():
            self.assertIsNone(re.search(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(", style), style)

    def test_inline_styles_keep_to_the_design(self):
        for style in inline_styles():
            self.assertIsNone(re.search(r"font-size:\s*[\d.]+(?:em|rem|%)", style), "use px sizes from DESIGN.md: " + style)
            for r in re.findall(r"border-radius:\s*([^;]+)", style):
                self.assertIn(r.strip(), ALLOWED_RADIUS, style)
            for sh in re.findall(r"box-shadow:\s*([^;]+)", style):
                self.assertIn(sh.strip(), {"0 1px 2px var(--shadow)", "none"}, style)

    def test_font_sizes_are_from_the_list(self):
        allowed = set(int(x) for x in re.search(r"Allowed sizes \(px\): ([\d, ]+)\.", DESIGN).group(1).replace(" ", "").split(",") if x)
        used = set(float(x) for x in re.findall(r"font-size:\s*([\d.]+)px", HTML))
        self.assertEqual(sorted(used - allowed), [], "font size not in DESIGN.md")
        self.assertEqual(re.findall(r"font-size:\s*[\d.]+(?:em|rem|%)", HTML), [], "DESIGN.md sizes are in px")

    def test_radii_are_from_the_list(self):
        used = set(v.strip() for m in re.findall(r"border-radius:\s*([^;}]+)", rules_outside_tokens()) for v in [m])
        self.assertEqual(sorted(used - ALLOWED_RADIUS), [], "radius not in DESIGN.md")

    def test_shadows_are_the_one_shadow(self):
        used = set(v.strip() for v in re.findall(r"box-shadow:\s*([^;}]+)", rules_outside_tokens()))
        self.assertEqual(sorted(used - {"0 1px 2px var(--shadow)", "none"}), [], "DESIGN.md allows one shadow")

    def test_gaps_and_margins_are_on_the_spacing_scale(self):
        # DESIGN.md, Shape and space: 4, 8, 12, 16, 20, 24 (and 40, 48 for page-level space); 0 and 2 are free
        scale = {0, 2, 4, 8, 12, 16, 20, 24, 40, 48}
        places = [(rules_outside_tokens(), "stylesheet")] + [(s, "inline style") for s in inline_styles()]
        for text, where in places:
            for decl in re.finditer(r"(?<![\w-])(gap|margin(?:-[a-z]+)?)\s*:\s*([^;}]+)", text):
                for v in re.findall(r"(?<![\w.-])(\d+)px", decl.group(2)):
                    self.assertIn(int(v), scale, where + ": " + decl.group(0))

    def test_padding_is_on_the_scale_except_the_listed_components(self):
        # DESIGN.md, Shape and space: padding uses the scale; the pill (2 10), tag chip (1 8) and text box (10 12) are written in the components table
        scale = {0, 2, 4, 8, 12, 16, 20, 24, 40, 48}
        allowed_rules = {".pill", ".tag", "input[type=text], input[type=password], input[type=search], input[type=number], select"}
        for rule in re.finditer(r"([^{}]+)\{([^}]*)\}", rules_outside_tokens()):
            selector = " ".join(rule.group(1).split())
            if selector in allowed_rules:
                continue
            for decl in re.finditer(r"(?<![\w-])padding(?:-[a-z]+)?\s*:\s*([^;]+)", rule.group(2)):
                for v in re.findall(r"(?<![\w.-])(\d+)px", decl.group(1)):
                    self.assertIn(int(v), scale, selector + ": " + decl.group(0))

    def test_buttons_are_never_separated_by_a_space_character(self):
        # a bare " " between two buttons gives about 4 px; use a flex group (class "toolbar" or "btns") with a gap
        bare = re.findall(r'(?:"\s+"|\[\s*"\s+")\s*,\s*h\("(?:button|a", \{ class: "btn)', HTML)
        self.assertEqual(bare, [], "separate buttons with a gap, not a space")

    def test_every_variable_used_is_defined(self):
        light, _ = blocks()
        used = set(re.findall(r"var\((--[a-z0-9]+)\)", HTML))
        self.assertEqual(sorted(used - set(light)), [])

    def test_fonts_are_the_three_in_the_design(self):
        stacks = set(re.findall(r"font-family:\s*([^;}]+)", rules_outside_tokens()))
        for s in stacks:
            self.assertTrue(any(f in s for f in ("Space Grotesk", "Inter", "JetBrains Mono", "inherit")), s)

    def test_each_of_the_three_fonts_is_bundled_with_the_app(self):
        faces = re.findall(r"@font-face\s*\{([^}]*)\}", CSS)
        for family in ("Space Grotesk", "Inter", "JetBrains Mono"):
            mine = [f for f in faces if '"%s"' % family in f]
            self.assertTrue(mine, family + " has no @font-face")
            for f in mine:
                self.assertRegex(f, r"url\(/fonts/[A-Za-z0-9-]+\.woff2\)", family)
        for f in faces:
            self.assertNotIn("local(", f)
            self.assertNotRegex(f, r"url\((?!/fonts/)")


class Structure(unittest.TestCase):
    def test_page_width_and_gutter(self):
        self.assertIn("max-width:1280px", re.sub(r"\s+", "", CSS))

    def test_page_footer_has_flickrs_notice_word_for_word(self):
        # Decision #251: Flickr's API terms ask for this notice prominently on the application; one footer on the page every tab shares.
        notice = "This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc."
        self.assertEqual(HTML.count("<footer>"), 1)
        footer = HTML[HTML.index("<footer>"):HTML.index("</footer>")]
        self.assertIn(notice, footer)
        self.assertIn("talks only to Flickr", footer)
        self.assertLess(HTML.index("</main>"), HTML.index("<footer>"))
        self.assertNotIn("flickr_logo", HTML)  # no Flickr logo without written permission
        self.assertRegex(re.sub(r"\s+", "", CSS), r"footer\{[^}]*color:var\(--mute2\);font-size:13px")

    def test_every_tab_starts_with_a_page_title(self):
        # DESIGN.md, Page structure: a page title outside any card. Each built tab calls pageHead(...) or draws its own h("h1", ...).
        # (Overview is the one exception: it opens with the Flickr library card.)
        script = HTML[HTML.index("<script>"):]
        for name in ("mountFolders", "mountSkipped", "mountReview", "mountBackups", "mountSettings"):
            start = script.index("\nfunction " + name + "(")
            end = re.search(r"\n(?:function|const|let) ", script[start + 1:])
            body = script[start:start + 1 + end.start()] if end else script[start:]
            self.assertGreater(len(body), 200, name + ": could not find the function body")
            self.assertTrue(re.search(r'pageHead\(|h\("h1"', body), name + " has no page title")

    def test_no_local_name_hides_a_shared_helper(self):
        # a local `const bar = ...` once hid the shared bar() helper and blanked the Folders list for an uploading folder
        script = HTML[HTML.index("<script>"):]
        for name in re.findall(r"^function (\w+)\(", script, re.M):
            self.assertIsNone(re.search(r"\b(?:const|let|var) " + name + r"\b", script), name + " is shadowed by a local name")

    def test_buttons_are_at_least_44_high(self):
        self.assertIn("min-height:44px", re.sub(r"\s+", "", CSS))

    def test_the_markup_never_uses_a_literal_colour_attribute(self):
        self.assertIsNone(re.search(r'(?:fill|stroke|color)="#', HTML))


if __name__ == "__main__":
    unittest.main()
