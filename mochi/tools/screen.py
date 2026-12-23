"""Phase 6: Mochi's eyes. Looks at the screen and explains what's there."""
import io

from mochi.tools import CONTEXT, SAFE, Result, ToolError, tool, win

LOOK_PROMPT = (
    "This is a screenshot of the user's Windows laptop screen. {question}\n"
    "Read any visible text carefully (error messages, file names, numbers). "
    "If there is an error, quote it exactly, explain in simple words what it means, "
    "and give clear steps to fix it. Ignore the small cute character (that's Mochi)."
)


def capture(area: str = "screen") -> bytes:
    """Screenshot as JPEG bytes. area: 'screen' or 'window' (the active window)."""
    try:
        from PIL import ImageGrab
    except ImportError:
        raise ToolError("Screen reading needs the Pillow package. Run setup.bat again.")
    bbox = None
    if area == "window":
        rect = win.foreground_rect()
        if rect and rect[2] - rect[0] > 50:
            bbox = rect[:4]
    img = ImageGrab.grab(bbox=bbox, all_screens=False)
    img = img.convert("RGB")
    img.thumbnail((1920, 1920))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


@tool("Look at the user's screen (or just the active window) and answer a question about it, "
      "e.g. explain an error, read text, describe what's open, or help with what they're doing.",
      {"question": ("string", "What to find out from the screen"),
       "area": ("string", "'screen' (default) or 'window' for only the active window", False)})
def look_at_screen(question: str, area: str = "screen") -> Result:
    gemini = CONTEXT.get("gemini")
    if gemini is None:
        raise ToolError("Looking at the screen needs Gemini as my brain.")
    image = capture("window" if area == "window" else "screen")
    answer = gemini.describe_image(image, LOOK_PROMPT.format(question=question))
    return Result("What I see on the screen:\n" + answer)
