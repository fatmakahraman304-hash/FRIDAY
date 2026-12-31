"""Local calculations and comparisons; inputs must be supplied by the user."""
import json
from core import studio_utilities as utilities

PLUGIN = {
    "name": "studio_utilities",
    "description": (
        "Yerel, salt okunur kesin hesaplar. operation ve arguments (JSON nesnesi) ver. "
        "convert {value,source,target} (m, cm, ft, in, m2, ha, donum = 1000 m² Türkiye, kibris_donumu = 1337,8 m², kg, ton, kn, tf, kpa, mpa, kgf/cm2, l, m3, c/f, km/h, knot, bar, psi, kwh, kcal, btu, kw, hp, evlek; kullanıcı 'dönüm' deyip ülkeyi söylemediyse ikisini de ver); portions {items:[{name,amount,unit}],old,new}; "
        "split_cost {amount,weights:[...]}; stats {values:[...]}; compare {before,after}; "
        "conflicts {events:[{start,end}]} (saat dilimli ISO tarihleri); "
        "text_diff {before,after}; dice {count,sides}; check_total {values,expected}; "
        "formula {kind,column,first,last} (SUM,AVERAGE,MIN,MAX,COUNT). "
        "task_schedule {tasks:[{id,minutes,depends:[id]}],workers?:1-20}: kritik yol, gecikme payı, isteğe bağlı kapasite çizelgesi; "
        "savings_plan {target,saved,months}: kalan tutarı tam aylar ve kuruşlar halinde böl; "
        "budget_summary {income,expenses:[{category,amount}]} aynı para birimi; "
        "weighted_options {weights:{criterion:weight},options:[{name,ratings:{criterion:0-10}}]}. "
        "trend {values:[...]}: eşit aralıklı gözlenen doğrusal eğilim, tahmin değil; "
        "data_quality {rows:[{column:value,...}]}: eksik değer ve karışık tür kontrolü. "
        "priority_matrix {tasks:[{name,important:bool,urgent:bool}]}: önem/aciliyet grupları; "
        "Bilinmeyen veri uydurma, dosya veya takvime eriştiğini iddia etme."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "operation": {"type": "STRING", "enum": list(utilities.OPERATIONS)},
        "arguments": {"type": "STRING", "description": "JSON object with exact inputs"},
    }, "required": ["operation","arguments"]},
}

def run(parameters, player=None, session_memory=None):
    try:
        raw = parameters.get("arguments", "{}")
        if isinstance(raw, str):
            if len(raw) > 90000:
                raise ValueError("Girdi çok uzun.")
            raw = json.loads(raw)
        if not isinstance(parameters.get("operation"), str):
            raise ValueError("Hangi hesap? Adı yazı olmalı.")
        result = utilities.run(parameters["operation"], raw)
        return "status=done\n" + json.dumps(result, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, ArithmeticError, KeyError) as exc:
        return "status=failed\n" + str(exc)[:240]
