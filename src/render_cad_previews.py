from pathlib import Path
import matplotlib.pyplot as plt
import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend


def render_dxf_to_png(dxf_path: Path, out_png: Path, dpi: int = 180) -> Path:
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()

    fig = plt.figure(figsize=(12, 8), dpi=dpi)
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    ctx = RenderContext(doc)
    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend).draw_layout(msp, finalize=True)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=dpi, facecolor="#0f172a")
    plt.close(fig)
    return out_png


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    cad_dir = root / "outputs" / "cad"
    preview_dir = cad_dir / "previews"

    targets = [
        ("site_layout_plan.dxf", "site_layout_plan.png"),
        ("single_line_diagram.dxf", "single_line_diagram.png"),
    ]
    for dxf_name, png_name in targets:
        dxf_path = cad_dir / dxf_name
        if dxf_path.exists():
            saved = render_dxf_to_png(dxf_path, preview_dir / png_name)
            print(f"Rendered: {saved}")


if __name__ == "__main__":
    main()
