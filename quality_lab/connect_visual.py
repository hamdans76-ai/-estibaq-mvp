"""Shared dark coverage indicator, including undefined denominator."""
import html

def ring(label, fraction, color):
    if color not in ("#39D6BE","#EAB308"):
        raise ValueError("invalid palette")
    if fraction is not None and not 0<=fraction<=1:
        raise ValueError("invalid fraction")
    value="—" if fraction is None else f"{round(100*fraction)}%"
    arc=(fraction or 0)*295.31
    label=html.escape(label)
    return f'<div style="text-align:center;background:#14253A;border-radius:16px;padding:12px"><svg viewBox="0 0 120 120" width="120" role="img" aria-label="{label} {value}"><circle cx="60" cy="60" r="47" fill="none" stroke="#294059" stroke-width="9"/><circle cx="60" cy="60" r="47" fill="none" stroke="{color}" stroke-width="9" stroke-linecap="round" stroke-dasharray="{arc:.2f} 295.31" transform="rotate(-90 60 60)"/><text x="60" y="67" fill="#F4F8FC" text-anchor="middle" font-size="23">{value}</text></svg><p>{label}</p></div>'
