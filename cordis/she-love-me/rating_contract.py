"""Boundary for model output. Errors carry only fixed field names, never chat text."""
from __future__ import annotations

import json
import re


class ReplyError(ValueError):
    def __init__(self, path: str, detail: str):
        self.path = path
        self.detail = detail
        super().__init__(detail)


def response_schema(numbers):
    """Share one reference enum, including when only a sparse sample was sent."""
    choices = sorted(numbers)
    if not choices or len(choices) > 640 or any(type(i) is not int or i < 1 for i in choices):
        raise ValueError('样本编号配置无效。')

    def obj(**props):
        return dict(type='object', properties=props, required=list(props), additionalProperties=False)

    def arr(name):
        return {'type': 'array', 'items': ref(name)}

    def ref(name):
        return {'$ref': '#/$defs/' + name}

    string = {'type': 'string'}
    refs = arr('number')
    note = ref('note')
    finding = dict(title=string, text=string, refs=refs)
    root = obj(
        stage=string, trend=string, verdict=string, findings=arr('finding'),
        portraits=obj(me=note, them=note), language=note, balance=note, gottman=note,
        signals=obj(passion=arr('event'), intimacy=arr('event'), commitment=arr('event')),
        warnings=arr('warning'), strategy=obj(stop=string, start=string, example=string, boundary=string),
        closing=string,
    )
    root['$defs'] = dict(
        number=dict(type='integer', enum=choices),
        note=obj(text=string, refs=refs),
        finding=obj(**finding),
        event=obj(why=string, refs=refs),
        warning=obj(rule=dict(type='string', enum=['C'+str(i) for i in range(1, 8)]), **finding),
    )
    return root


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ReplyError('$', 'AI 回复含有重名字段，无法确定以哪一项为准。')
        obj[key] = value
    return obj


def _bad_constant(_):
    raise ReplyError('$', 'AI 回复含有无效的数字。')


def _untrail(text):
    """Remove a trailing comma outside a quoted string. Never patch the values."""
    out = []
    quoted = escaped = False
    for c in text:
        if quoted:
            if escaped:
                escaped = False
            elif c == '\\':
                escaped = True
            elif c == '"':
                quoted = False
        elif c == '"':
            quoted = True
        elif c in ']}':
            i = len(out)-1
            while i >= 0 and out[i] in ' \r\n\t':
                i -= 1
            if i >= 0 and out[i] == ',':
                j = i-1
                while j >= 0 and out[j] in ' \r\n\t':
                    j -= 1
                if j >= 0 and out[j] not in '[{,':
                    out[i] = ' '
        out.append(c)
    return ''.join(out)


def parse_model(text):
    if not isinstance(text, str) or len(text) > 500000:
        raise ReplyError('$', 'AI 回复类型错误或长度超过限制。')
    text = text.strip().lstrip('\ufeff').strip()
    if not text:
        raise ReplyError('$', 'AI 返回了空回复。')
    decoder = json.JSONDecoder(object_pairs_hook=_unique, parse_constant=_bad_constant)
    try:
        if text.startswith('"'):
            wrapped = decoder.decode(text)
            if not isinstance(wrapped, str):
                raise ReplyError('$', 'AI 回复缺少分析对象。')
            text = wrapped.strip()
        start = text.find('{')
        if start < 0 or '[' in text[:start]:
            raise ReplyError('$', 'AI 回复没有提供单个 JSON 分析对象。')
        raw = text[start:]
        try:
            result, end = decoder.raw_decode(raw)
        except json.JSONDecodeError:
            raw = _untrail(raw)
            result, end = decoder.raw_decode(raw)
        if any(c in raw[end:] for c in '{}[]'):
            raise ReplyError('$', 'AI 返回了多个结果或多余的括号，无法确认唯一的分析。')
        # Reject isolated surrogate code points before writing a UTF-8 report.
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
        return result
    except ReplyError:
        raise
    except json.JSONDecodeError as exc:
        raise ReplyError('$', f'AI 回复的 JSON 不完整或格式有误（第 {exc.lineno} 行，第 {exc.colno} 列）。') from None
    except (ValueError, RecursionError, OverflowError):
        raise ReplyError('$', 'AI 回复的嵌套、编码或数字格式有误。') from None


def evidence(item, ids, path, label, optional=False):
    """Accept only exact, unambiguous indices present in this particular packet."""
    nums = item.get('refs', []) if isinstance(item, dict) else []
    field = path + '.refs'
    if not isinstance(nums, list) or len(nums) > 24:
        raise ReplyError(field, label + '的引用应是最多 24 个编号组成的数组。')
    if not optional and not nums:
        raise ReplyError(field, label + '缺少原话引用。')
    found = {}
    for n in nums:
        if isinstance(n, str) and re.fullmatch(r'[1-9][0-9]{0,2}', n.strip()):
            n = int(n.strip())
        if type(n) is not int or n not in ids:
            raise ReplyError(field, label + f'的引用编号不在本次 {len(ids)} 条样本中，或编号格式有误。')
        found[ids[n]] = None
    return list(found)
