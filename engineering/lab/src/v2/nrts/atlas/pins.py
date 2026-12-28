"""Reviewed pin designations. Exact ordering codes only, never a net-based inference.

Sources identify a package pin, not installation, signal direction or protocol use.
Minimized factual extracts, no remote requests and no local design content.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    group: str
    title: str
    function: str
    publication: str
    url: str
    pins: tuple[tuple[str, str, str], ...] = ()


def _ti(publication, part, page):
    return publication + " 表 5-1", f"https://www.ti.com/lit/ds/symlink/{part}.pdf#page={page}"


CODES = {
    "INA3221AQRGVRQ1": Product("电流监测", "电流监测器", "检测分流电压和总线电压",
        *_ti("SBOS776D · RGV", "ina3221-q1", 3), (("5", "A0", "地址选择端"), ("7", "SDA", "数据端"))),
    "TMP119AIYBGR": Product("温度采集", "温度传感器", "测量温度",
        *_ti("SNIS236 · YBG", "tmp119", 5), (("A1", "SDA", "数据端"),)),
    "TMP461MDGSTEP": Product("温度采集", "温度传感器", "测量温度",
        *_ti("SNIS241 · DGS", "tmp461-ep", 4), (("1", "SDA", "数据端"),)),
    "TCA9548ARGERQ1": Product("通道切换", "通道开关", "切换通道",
        *_ti("SCPS273C · RGE", "tca9548a-q1", 3), (("1", "SD0", "通道数据端"),)),
    "RV-3032-C7-32.768KHZ-2.5PPM-TA-QA": Product("时钟通信", "实时时钟", "提供时钟与日历",
        "RV-3032-C7 应用手册 §2.1", "https://www.microcrystal.com/fileadmin/Media/Products/RTC/"
        "App.Manual/RV-3032-C7_App-Manual.pdf#page=10", (("2", "SDA", "数据端"),)),
    "1410189-3": Product("板间连接", "板间连接器", "提供板间接点",
        "泰科电子产品规格", "https://www.te.com/en/product-1410189-3.html"),
    "0201WMF4701TEE": Product("电阻支路", "贴片电阻", "标称 4.7 千欧",
        "立创商城元件规格", "https://www.lcsc.com/product-detail/"
        "Chip-Resistor-Surface-Mount_Uniroyal-Elec-0201WMF4701TEE_C270346.html"),
}


def lookup(code, number, catalog=CODES):
    product = catalog.get(code)
    if not product:
        return dict(group="用途待核实", title="器件", function="用途待核实",
                    role="接点用途待核实", number=number, signal=None, citation=None)
    matches = [(sym, text) for pin, sym, text in product.pins if pin == number]
    pin, role = matches[0] if len(matches) == 1 else (None, "接点用途待核实")
    if not matches and product.group in ("板间连接", "电阻支路"):
        role = "连接端" if product.group == "板间连接" else "电阻端"
    return dict(group=product.group, title=product.title, function=product.function,
                role=role, signal=pin, number=number,
                citation=dict(title=product.publication, url=product.url))
