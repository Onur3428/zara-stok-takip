import json, time
import checker, scraperHelpers as sh
P=[("relaxed-fit-wool-blend-coat","08281615","557384785"),("wool-blend-regular-fit-cardigan","02893340","556177528"),("wool-blend-regular-fit-cardigan","02893340","556955216"),("100-wool-lightweight-jumper","02893366","567146844"),("supima--long-sleeve-t-shirt","01887429","596518873"),("cable-knit-cotton-and-wool-jumper","09598333","561140573"),("hard-rock-international--contrast-t-shirt","04233300","569375527")]
JS="""
const t=s=>document.querySelector(s)?.innerText?.trim()||null;
const ld=[...document.querySelectorAll('script[type="application/ld+json"]')].flatMap(s=>{try{return [JSON.parse(s.textContent)].flat()}catch{return []}}).filter(p=>['Product','ProductGroup'].includes(p?.['@type'])).map(p=>({name:p.name,color:p.color||[p.hasVariant||[]].flat()[0]?.color,sku:p.sku,img:JSON.stringify(p.image||'').slice(0,160),n:[p.hasVariant||[]].flat().length}));
return {url:location.href,title:document.title,h1:t('h1'),color:t('[data-qa-qualifier="product-detail-info-color"]')||t('.product-color-extended-name')||t('[class*="color-extended-name"]'),price:t('.price__amount, [data-qa-qualifier="price-amount-current"]'),canonical:document.querySelector('link[rel=canonical]')?.href,ld:ld.slice(0,2),og:document.querySelector('meta[property="og:image"]')?.content}
"""
d=checker._create_driver()
for slug,code,v1 in P:
    for tag,u in (("CN",f"https://www.zara.cn/cn/en/{slug}-p{code}.html?v1={v1}&v2=2439352"),("TR",f"https://www.zara.com/tr/tr/{slug}-p{code}.html?v1={v1}")):
        try:
            try: d.get(u)
            except checker.TimeoutException: print("timeout")
            for _ in range(8):
                rows=d.execute_script(sh._ZARA_SIZES)
                if rows: break
                time.sleep(.5)
            src="sel"
            if not rows: rows=d.execute_script(sh._ZARA_PRODUCT_DATA); src="ld"
            print("RES",tag,code,v1,json.dumps(d.execute_script(JS),ensure_ascii=False),src,rows,flush=True)
        except Exception as e: print("RES",tag,code,v1,"ERR",checker._short_error(e)[:200],flush=True)
        time.sleep(2)
d.quit()
