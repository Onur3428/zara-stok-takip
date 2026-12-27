import checker, scraperHelpers as sh
B="https://www.zara.com/tr/tr/"
d=checker._create_driver()
for u in ("yunlu-relaxed-fit-ceket-p02949002.html?v1=567530968","yunlu-relaxed-fit-kaban-p08281615.html?v1=557384785","yunlu-relaxed-fit-kaban-p08281615.html?v1=557384787","yun-karisimli-regular-fit-hirka-p02893340.html?v1=556177528","yun-karisimli-regular-fit-hirka-p02893340.html?v1=556955216"):
    d.get(B+u); print("RES",u,sh.get_stock_zara(d,["S","M","L","XL"],log=lambda m:print("RES  ",m),timeout=5),flush=True)
d.quit()
