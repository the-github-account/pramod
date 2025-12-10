# sparkline.py
import matplotlib.pyplot as plt
import base64
from io import BytesIO

def sparkline_base64(values):
    fig, ax = plt.subplots(figsize=(2, 0.35))
    ax.plot(values, linewidth=1.25)
    ax.fill_between(range(len(values)), values, alpha=0.08)
    ax.set_xticks([]); ax.set_yticks([])
    for spine in ax.spines.values(): spine.set_visible(False)
    buf = BytesIO(); fig.savefig(buf, format='png', dpi=100, bbox_inches='tight'); plt.close(fig); buf.seek(0)
    return 'data:image/png;base64,' + base64.b64encode(buf.read()).decode('ascii')
