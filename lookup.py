import json, time
import checker, scraperHelpers as sh
JS="""
return [...document.querySelectorAll('script[type="application/ld+json"]')].flatMap(s=>{try{return [JSON.parse(s.textContent)].flat()}catch{return []}}).filter(p=>['Product','ProductGroup'].includes(p?.['@type'])).map(p=>({keys:Object.keys(p),first:JSON.stringify([p.hasVariant||[]].flat()[0]).slice(0,1200),rows:[p.hasVariant||[]].flat().map(v=>[v.color,v.size?.name??v.size,v.sku,[v.offers||[]].flat().map(o=>[o.availability?.split('/').pop(),o.url])])}))
"""
d=checker._create_driver()
for u in ("https://www.zara.com/tr/tr/yunlu-relaxed-fit-kaban-p08281615.html?v1=557384785","https://www.zara.com/tr/tr/yun-karisimli-regular-fit-hirka-p02893340.html?v1=556955216"):
    d.get(u)
    t=time.time(); rows=[]
    while time.time()-t<10 and not rows: rows=d.execute_script(sh._ZARA_SIZES); time.sleep(.5)
    print("RES",u[-40:],"selector",rows)
    for p in d.execute_script(JS):
        print("RES keys",p["keys"]); print("RES first",p["first"])
        for r in p["rows"]: print("RES v",json.dumps(r,ensure_ascii=False))
d.quit()
