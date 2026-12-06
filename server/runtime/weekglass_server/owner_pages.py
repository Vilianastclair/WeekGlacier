"""Responsive operations views. Fast, passwordless same-origin forms for the signed-in owner."""
from urllib.parse import urlencode

from . import billing
from .branding import BRAND_NAME
from .console_pages import (_CN as CN, _ORDERS, _STATES, _feedback, _form, _heading, _shell,
                            _status, amount, date, e)
from .protocol import DEVICE_PLATFORM_LABELS, now, stamp

ACTIONS = {
    'suspend': '暂停账号', 'resume': '恢复登录', 'revoke_devices': '退出所有会话', 'revoke_device': '断开应用设备',
    'revoke_session': '退出网页登录', 'change_grant': '设置赠送权益', 'quick_grant': '快捷赠送权益',
    'revoke_grant': '取消赠送权益', 'create_account': '创建账号', 'issue_recovery': '签发恢复码',
    'set_password': '重置用户密码', 'verify_pending_email': '直接验证邮箱', 'set_email': '绑定并验证邮箱',
    'clear_email': '清空邮箱', 'reset_export': '重置到期导出', 'delete_account': '删除用户账号',
    'close_order': '关闭未付订单', 'reconcile_order': '向渠道核对订单',
}
_NOTICES = {
    'suspend': '账号已暂停，原会话已撤销。', 'resume': '账号已恢复，可重新登录。',
    'revoke_devices': '会话已退出；若为自己的账号，已保留当前浏览器。',
    'revoke_device': '已断开选定的应用设备。', 'revoke_session': '已退出选定的网页登录。',
    'change_grant': '赠送权益已更新，已购时段不变。', 'quick_grant': '快捷赠送已生效。',
    'revoke_grant': '赠送权益已取消，已购时段不变。',
    'set_password': '用户密码已直接更新，该用户的旧登录会话已全部退出。',
    'verify_pending_email': '待验证邮箱已直接设为已验证状态。',
    'set_email': '邮箱已绑定并设为已验证状态。',
    'clear_email': '该账号的邮箱记录已清空。',
    'reset_export': '已重置到期导出记录，用户到期后可再次自助导出。',
    'delete_account': '该普通用户账号已删除。',
    'close_order': '未付订单已关闭。',
    'reconcile_expired': '批量过期订单核对已完成。',
    'waffo_ok': 'Waffo Live 线上收银台与商品价格检测通过。',
    'waffo_fail': 'Waffo Live 检测发现异常，请查看下方详情。',
    'smtp_ok': 'SMTP 邮件通道检测正常。',
    'smtp_fail': 'SMTP 邮件通道连接失败。',
    'checked': '已立即向 Waffo 核对最新状态。',
    'not_due': '渠道正在核对中，请稍后再试。',
    'unavailable': '暂未取得可验证的渠道响应。订单状态未因连接失败而改变。',
    'unverified': '收到未通过验证的渠道结果。只应用了通过验证的事件，请查看当前状态。',
    'no_link': '此订单从未向收银台发出可用链接，已自动关闭。',
}
_SECTIONS = (('overview', '', '概览'), ('users', '/users', '用户'), ('orders', '/orders', '订单'),
             ('audit', '/audit', '审计'), ('service', '/service', '运行状态'))
_USER_STATES = {'enabled': '可登录', 'suspended': '已暂停'}
_EMAIL_STATES = {'verified': '已验证', 'unverified': '待验证', 'no_email': '未填写'}
_ORDER_STATES = {'unresolved': '未完成', 'in_flight': '渠道待核对', **_ORDERS}
_REFUND_STATES = {'pending': '处理中', 'succeeded': '已退款', 'failed': '失败'}
_EVENT_STATES = {'applied': '已入账', 'deferred': '待处理', 'rejected': '未通过'}
_OUTCOMES = {'requested': '已开始核对', 'not_due': '等待检查窗口', 'unavailable': '渠道暂无响应',
             'unverified': '有渠道结果未通过验证', 'checked': '渠道核对完成', 'no_link': '未发出可用链接'}
_AUDIT_FIELDS = {'enabled': '允许登录', 'devices': '已连接应用设备', 'browsers': '有效网页登录',
                 'grant_until': '赠送到期', 'gift_active': '有效赠送', 'recovery_configured': '已设置恢复码',
                 'recovery_generation': '恢复码版本', 'verified_email': '已验证邮箱', 'pending_email': '待验证邮箱',
                 'password_reset': '密码已重置', 'password_preset': '预设初始密码', 'export_claims': '到期导出记录数',
                 'username': '用户名', 'deleted': '账号已删除',
                 'device_id': '设备 ID', 'session_id': '浏览器会话编号', 'order_status': '订单状态',
                 'check_result': '渠道核对'}
_QUICK_GRANTS = ((7, '+7 天'), (30, '+30 天'), (90, '+90 天'), (365, '+365 天'), (36500, '永久（2099）'))


def _url(base, filters=None, **extra):
    values = {**(filters or {}), **extra}
    query = urlencode({key: value for key, value in values.items() if value and not (key == 'page' and value == 1)})
    return base + (f'?{query}' if query else '')


def users_url(filters):
    return _url('/account/admin/users', filters)


def _admin(section, title, profile, csrf, body):
    nav = '<nav class="owner-nav" aria-label="管理后台">' + ''.join(
        '<a href="/account/admin' + path + '"' + (' aria-current="page"' if section == key else '') + f'>{label}</a>'
        for key, path, label in _SECTIONS) + '</nav>'
    return _shell(title, nav + body, profile=profile, csrf=csrf, section='admin')


def _section(title, body, *, cls=''):
    return f'<section class="sheet owner-section {cls}"><h2>{title}</h2>{body}</section>'


def _values(items):
    return '<dl class="identity-list owner-values">' + ''.join(
        f'<dt>{label}</dt><dd>{value}</dd>' for label, value in items) + '</dl>'


def _short_link(path, text):
    return f'<a href="{e(path)}">{e(text)}</a>'


def _button_link(path, text, primary=False, small=False):
    cls = 'button ' + ('primary' if primary else 'secondary') + (' small' if small else '')
    return f'<a class="{cls}" href="{e(path)}">{e(text)}</a>'


def _selector(name, label, choices, filters):
    options = '<option value="">全部</option>' + ''.join(
        f'<option value="{e(key)}"' + (' selected' if filters.get(name) == key else '') + f'>{e(value)}</option>'
        for key, value in choices.items())
    return f'<label>{label}<select name="{name}">{options}</select></label>'


def _search(base, filters, placeholder, selectors):
    groups = ''.join(_selector(name, label, choices, filters) for name, label, choices in selectors)
    reset = _short_link(base, '清除筛选') if any(v for key, v in filters.items() if key != 'page') else ''
    return f'''<form class="search owner-search" method="get" action="{base}">
      <label class="search-query">搜索<input name="q" value="{e(filters["q"])}" placeholder="{e(placeholder)}" maxlength="254"></label>
      {groups}<button type="submit" class="button secondary">筛选</button>{reset}</form>'''


def _pages(base, filters, more):
    page = filters['page']
    if page == 1 and not more:
        return ''
    items = ''.join(_short_link(_url(base, filters, page=target), label) for target, enabled, label in
                    ((page-1, page>1, '上一页'), (page+1, more, '下一页')) if enabled)
    return f'<nav class="pagination" aria-label="分页"><span>第 {page} 页</span>{items}</nav>'


def _audit_value(key, value):
    if value is None:
        return '无'
    if type(value) is bool:
        return '是' if value else '否'
    if key == 'grant_until':
        return date(value, time=True)
    if key == 'order_status':
        return _ORDERS.get(value, value)
    if key == 'check_result':
        return _OUTCOMES.get(value, value)
    return value


def _changes(phase, values):
    if not values:
        return ''
    result = ((label, e(_audit_value(key, values[key]))) for key, label in _AUDIT_FIELDS.items() if key in values)
    return f'<div class="audit-diff"><h3>{phase}</h3>{_values(result)}</div>'


def _audit_rows(rows, *, detailed=False):
    body = []
    for row in rows:
        resource = 'orders' if row['subject_kind'] == 'order' else 'users'
        label = row['subject_name'] or str(row['subject_id'])
        subject = (_short_link(f'/account/admin/{resource}/{row["subject_id"]}', label)
                   if row['subject_name'] or row['subject_kind'] == 'order' else e(label))
        action_label = ACTIONS.get(row['action'], row['action'])
        caption = f'<strong>{e(action_label)}</strong><span>{subject}</span>'
        when = f'<time>{date(row["occurred_at"], time=True)}</time>'
        if not detailed:
            body.append(f'<div class="audit-row"><div>{caption}</div>{when}</div>')
            continue
        detail = row['details']
        before = _changes('操作前', detail.get('before', {}))
        after = _changes('操作后', detail.get('after', {}))
        previous = f'<p>赠送期限 {row["days"]} 天</p>' if row['days'] is not None else ''
        actor = e(row['actor_name'] or row['actor_id'])
        reason = e(row['reason'] or '后台操作')
        record = f'早期记录 {row["action_id"]}' if row['legacy'] else f'记录 {row["action_id"]}'
        body.append(f'''<article class="owner-audit"><div class="audit-row"><div>{caption}</div>{when}</div>
          <p class="owner-reason">{reason}</p><details><summary>查看变更</summary>
          <p>操作者 {actor}　{record}</p>{previous}
          <div class="audit-pair">{before}{after}</div></details></article>''')
    return ''.join(body) or '<p class="empty-line">还没有符合条件的操作记录。</p>'


def _action(target, csrf, action, label, *, data=None, fields='', primary=False, destructive=False,
            small=False, with_reason=False):
    reason = ('<label class="field">备注（选填）<input name="reason" maxlength="240" '
              'placeholder="可留空，自动记录操作摘要"></label>') if with_reason else ''
    kind = 'button ' + ('destructive' if destructive else 'primary' if primary else 'secondary') + (' small' if small else '')
    return _form(e(target), csrf, label, fields=fields + reason,
                 data={'action': action, **(data or {})}, kind=kind)


def _operation(label, explanation, form, *, danger=False, open_default=False):
    cls = 'setting owner-operation' + (' danger' if danger else '')
    attr = ' open' if open_default else ''
    return f'<details class="{cls}"{attr}><summary>{label}</summary><p>{explanation}</p>{form}</details>'


def recovery_state(version, generation):
    return f'{version}:{generation}'


def overview(profile, csrf, metrics, inbox, audit):
    headline = _heading('运营概览', f'{BRAND_NAME} 管理后台', '免密直达用户权益、账号维护与 Waffo 收款状态。')
    indicators = (
        ('云端账号', metrics['accounts'], f'近 7 天新增 {metrics["new_accounts"]}', '/account/admin/users'),
        ('已开通同步', metrics['active'], '包含已购和赠送时段', '/account/admin/users?state=enabled&service=active'),
        ('应用设备', metrics['devices'], '当前未断开的客户端', '/account/admin/users'),
        ('暂停账号', metrics['suspended'], '登录已停用', '/account/admin/users?state=suspended'),
    )
    cards = ''.join(f'''<a class="sheet owner-kpi" href="{e(path)}"><span>{label}</span>
      <strong>{count}</strong><small>{detail}</small></a>''' for label, count, detail, path in indicators)
    tasks = []
    for key, state, title, detail in (
        ('processing', 'processing', '支付待核对', '查看渠道尚未确认或已过期的订单'),
        ('pending', 'pending', '待支付订单', '可关闭尚未送出收银台的订单'),
        ('refund_pending', 'refund_pending', '退款待确认', '查看渠道退款记录'),
    ):
        if inbox[key]:
            link = '/account/admin/orders?state=in_flight' if key == 'processing' else f'/account/admin/orders?state={state}'
            tasks.append(f'''<a class="owner-task" href="{link}"><div><strong>{title}</strong><p>{detail}</p></div>
              {_status(str(inbox[key])+' 笔', 'warning')}</a>''')
    tasks = ''.join(tasks) or '<p class="empty-line">暂时没有待处理的订单。</p>'
    quick_bar = '<div class="owner-quick">' + _button_link('/account/admin/users/new', '创建新用户', True) + _button_link(
        '/account/admin/service', '检测支付与服务')
    if inbox['processing']:
        quick_bar += _action('/account/admin/orders/reconcile-expired', csrf, 'reconcile_expired',
                             '一键核对过期订单', small=False)
    quick_bar += '</div>'
    work = _section('订单待办', tasks + '<div class="owner-quick">' + _button_link('/account/admin/orders', '查看订单') + '</div>')
    log = _section('最近操作', _audit_rows(audit) + '<div class="owner-quick">' + _button_link('/account/admin/audit', '打开审计') + '</div>')
    return _admin('overview', f'{BRAND_NAME} 管理后台', profile, csrf,
                  headline + quick_bar + f'<div class="owner-kpis">{cards}</div><div class="owner-grid">{work}{log}</div>')


def users(profile, csrf, rows, filters, more, notice=None):
    start = '/account/admin/users'
    search = _search(start, filters, '用户名、邮箱或账号 ID',
                     (('state', '账号状态', _USER_STATES), ('service', '云同步', {k: _STATES[k] for k in
                      ('active', 'expired', 'not_subscribed')}), ('email', '邮箱验证', _EMAIL_STATES)))
    people = []
    for row in rows:
        uri = _url(f'/account/admin/users/{row["account_id"]}', filters)
        title = row['verified_email'] or row['pending_email'] or row['username']
        label = _USER_STATES['enabled' if row['enabled'] else 'suspended']
        until_text = f'　到期 {date(row["active_until"])}' if row.get('active_until') else ''
        quick_30 = _action(uri, csrf, 'quick_grant', '+30天', data={'days': '30', 'return_to': 'users'}, small=True)
        quick_365 = _action(uri, csrf, 'quick_grant', '+1年', data={'days': '365', 'return_to': 'users'}, small=True)
        people.append(f'''<article class="owner-row"><div><strong>{_short_link(uri, title)}</strong>
          <p>{date(row['created_at'])} 注册　{row['active_devices']} 台设备{until_text}</p></div>
          <div class="owner-badges">{_status(label, "success" if row["enabled"] else "warning")}
          {_status(_STATES[row["service_status"]], "success" if row["service_status"] == "active" else "neutral")}</div>
          <div class="owner-inline-actions">{quick_30}{quick_365}{_button_link(uri, '管理', small=True)}</div></article>''')
    results = ''.join(people) or '<p class="empty-line">未找到匹配的账号。</p>'
    return _admin('users', f'{BRAND_NAME} 云端用户', profile, csrf,
        '<div class="owner-head">' + _heading('账号管理', '云端用户', '快捷赠送、改密、验证邮箱、管理会话与删除账号。')
        + _button_link('/account/admin/users/new', '创建账号', True) + '</div>'
        + _feedback(_NOTICES.get(notice))
        + f'<section class="sheet owner-section">{search}{results}{_pages(start, filters, more)}</section>')


def new_user(profile, csrf):
    grant_options = ''.join(f'<option value="{d}">{lbl}</option>' for d, lbl in (
        (0, '暂不赠送'), (7, '直接赠送 7 天'), (30, '直接赠送 30 天'),
        (90, '直接赠送 90 天'), (365, '直接赠送 365 天'), (36500, '永久（至 2099 年）'),
    ))
    fields = (
        '<label class="field">用户名（必填）<input name="username" required minlength="3" maxlength="80" '
        'spellcheck="false" autocapitalize="none" placeholder="3 至 80 位字母、数字或 _.@+-"></label>'
        '<label class="field">绑定邮箱（选填，填后直接设为已验证）<input name="email" type="email" maxlength="254" '
        'placeholder="user@example.com"></label>'
        '<label class="field">直接设定初始密码（选填，8 位以上；留空则仅生成恢复码）'
        '<input name="initial_password" type="text" minlength="8" maxlength="128" autocomplete="off" '
        'placeholder="可留空"></label>'
        f'<label class="field">开号同时赠送云同步<select name="grant_days">{grant_options}</select></label>'
    )
    create = _action('/account/admin/users/new', csrf, 'create_account', '立即创建账号',
                     fields=fields, primary=True, with_reason=True)
    return _admin('users', f'创建 {BRAND_NAME} 账号', profile, csrf,
        _short_link('/account/admin/users', '返回用户列表') + _heading('账号管理', '创建账号',
        '一步完成建号、绑邮箱、设初始密码与赠送云同步，无需输入管理员密码。') + _section('账号资料', create))


def recovery(profile, csrf, aid, username, key, *, new=False, email=None, password_set=False, grant_days=0):
    if new and password_set:
        copy = '账号已创建并已设置初始密码，同时生成了备用一次性恢复码。'
    elif new:
        copy = '将用户名与恢复码交给本人；对方可通过「找回密码」设置自己的密码。'
    else:
        copy = '新恢复码已替换旧码，请交给账号本人使用。'
    rows = [('用户名', f'<code>{e(username)}</code>')]
    if email:
        rows.append(('已验证邮箱', f'<code>{e(email)}</code>'))
    if grant_days:
        rows.append(('初始赠送', '永久（至 2099 年）' if grant_days == 36500 else f'{grant_days} 天'))
    rows.append(('一次性恢复码', f'<code class="owner-code">{e(key)}</code>'))
    body = _values(rows) + '<p class="owner-secret-note">此恢复码只显示这一次。</p>' + _button_link(
        f'/account/admin/users/{aid}', '进入用户详情', True)
    return _admin('users', '交付账号凭据', profile, csrf, _heading('账号凭据', '创建与恢复信息', copy) + _section('账号凭据', body))


def _grant_controls(target, csrf, row):
    old = row['grant_until']
    active = old and old > now()
    data = {'expected': stamp(old) if old else ''}
    quick_buttons = ''.join(
        _action(target, csrf, 'quick_grant', label, data={'days': str(days)}, primary=(days == 30), small=True)
        for days, label in _QUICK_GRANTS
    )
    if active:
        quick_buttons += _action(target, csrf, 'revoke_grant', '取消赠送', data=data, destructive=True, small=True)
    bar = f'<div class="owner-quick">{quick_buttons}</div>'
    current = old.astimezone(CN).strftime('%Y-%m-%dT%H:%M') if active else ''
    fields = f'<label class="field">到期日期和时间（北京时间）<input name="until" type="datetime-local" value="{current}" required></label>'
    set_form = _action(target, csrf, 'change_grant', '保存赠送期限', fields=fields, data=data, primary=True, with_reason=True)
    actions = bar + _operation('自定义精确到期时间', '按指定北京时间到期，不收款；已购付费时段不受影响。', set_form)
    return actions


def _devices(target, csrf, devices):
    result = []
    for dev in devices:
        connected = not dev['revoked_at']
        status = _status('已连接', 'success') if connected else _status('已断开')
        title = e(dev['display_name'])
        meta = DEVICE_PLATFORM_LABELS.get(dev['platform'], '其他设备') + (
            f' {e(dev["app_version"])}' if dev['app_version'] else '')
        when = '上次登记 ' + date(dev['last_seen_at'], time=True)
        if not connected:
            when += '，断开于 ' + date(dev['revoked_at'], time=True)
        btn = (_action(target, csrf, 'revoke_device', '断开设备', data={'device_id': dev['device_id']}, small=True)
               if connected else '')
        result.append(f'<article class="owner-session"><div class="owner-session-top"><div><strong>{title}</strong>{status}</div>{btn}</div><p>{meta}　{when}</p></article>')
    caption = '<p>最多显示最近 30 个设备。</p>' if len(devices) == 30 else ''
    return (''.join(result) or '<p class="empty-line">没有设备连接记录。</p>') + caption


def _browsers(target, csrf, browsers, current):
    result = []
    for row in browsers:
        own = row['session_id'] == current
        short = str(row['session_id']).split('-', 1)[0]
        title = '当前浏览器' if own else f'网页登录 {short}'
        state = _status('此会话', 'success') if own else ''
        btn = ('' if own else _action(target, csrf, 'revoke_session', '强制退出',
               data={'session_id': row['session_id']}, small=True))
        result.append(f'''<article class="owner-session"><div class="owner-session-top"><div><strong>{title}</strong>{state}</div>{btn}</div>
          <p>{date(row['created_at'], time=True)} 登录，有效至 {date(row['expires_at'], time=True)}</p></article>''')
    caption = '<p>最多显示最近 30 个有效会话。</p>' if len(browsers) == 30 else ''
    return (''.join(result) or '<p class="empty-line">没有有效的网页登录。</p>') + caption


def user(profile, identity, row, rights, claim, devices, browsers, usage, orders, filters, notice):
    uid, csrf = row['account_id'], identity['csrf']
    own = uid == identity['account_id']
    name = row['verified_email'] or row['pending_email'] or row['username']
    target = _url(f'/account/admin/users/{uid}', filters)
    base = _short_link(users_url(filters), '返回用户列表') + _heading(
        '账号详情', name, f'{date(row["created_at"])} 注册' + ('　当前所有者' if own else ''))
    email_state = 'verified' if row['verified_email'] else 'unverified' if row['pending_email'] else 'no_email'
    email_display = row['verified_email'] or row['pending_email'] or '未填写'
    profile_rows = [('用户名', f'<code>{e(row["username"])}</code>'),
                    ('账号 ID', f'<code>{uid}</code>'), ('登录许可', '可登录' if row['enabled'] else '已暂停'),
                    ('邮箱', f'<code>{e(email_display)}</code>（{_EMAIL_STATES[email_state]}）'),
                    ('验证时间', date(row['email_verified_at'], time=True)),
                    ('恢复码', '已设置' if row['recovery_configured'] else '未设置'),
                    ('日程用量', f'{usage["events"]} 项，{usage["storage_bytes"]/1048576:.2f} MiB'),
                    ('最近云端上传', date(usage['last_upload'], time=True))]
    export_tools = ('<div class="owner-quick">'
                    + _button_link(f'/account/admin/users/{uid}/calendar', '导出该用户日程 JSON', small=True)
                    + _action(target, csrf, 'reset_export', '重置到期导出机会', small=True)
                    + '</div>')
    account_section = _section('账号与用量', _values(profile_rows) + export_tools)
    end_label = '连续服务到期' if rights['status'] == 'active' else '服务结束时间'
    gift = row['grant_until']
    gift_active = gift and gift > now()
    allowance = ('已完成' if claim and claim['completed_at'] else '可自助导出' if
                 rights['status'] == 'expired' and rights['export_allowed'] else '无到期导出待处理')
    periods = rights['paid_periods']
    covered = ''.join(f'''<li>{date(p['start_at'], time=True)} 至 {date(p['end_at'], time=True)}
        {_short_link('/account/admin/orders/'+str(p['checkout_id']), '查看订单')}</li>''' for p in periods)
    services = _values((('云同步权益', _STATES[rights['status']]), (end_label, date(rights['current_period_end'], time=True)),
                        ('赠送权益', ('有效至 ' if gift_active else '已结束于 ') + date(gift, time=True) if gift else '未设置'),
                        ('到期导出', allowance)))
    services += '<h3>一键快捷赠送（免密立即生效）</h3>' + _grant_controls(target, csrf, row)
    services += '<h3>已购有效或待生效时段</h3>' + (f'<ul class="owner-periods">{covered}</ul>' if covered else
                                                     '<p>没有有效或待生效的付费时段。</p>')
    quick_ops = '<div class="owner-quick">'
    if row['pending_email']:
        quick_ops += _action(target, csrf, 'verify_pending_email', f'直接验证邮箱（{row["pending_email"]}）',
                             primary=True, small=True)
    quick_ops += _action(target, csrf, 'revoke_devices', '退出其他登录' if own else '退出所有登录', small=True)
    if not own:
        action = 'suspend' if row['enabled'] else 'resume'
        quick_ops += _action(target, csrf, action, ACTIONS[action], data={'expected': int(row['enabled'])},
                             destructive=(action == 'suspend'), small=True)
        if row['enabled']:
            quick_ops += _action(target, csrf, 'issue_recovery', '一键生成新恢复码',
                                 data={'expected': recovery_state(row['credential_version'], row['recovery_generation'])},
                                 small=True)
    quick_ops += '</div>'

    advanced = ''
    if not own:
        pw_field = '<label class="field">新密码（8 至 128 位）<input name="new_password" type="text" required minlength="8" maxlength="128" autocomplete="off" placeholder="直接为用户设置新密码"></label>'
        advanced += _operation('直接重置用户密码', '立即生效并踢出该用户的所有旧会话，无需原密码或恢复码。',
                               _action(target, csrf, 'set_password', '保存新密码', fields=pw_field, primary=True))
    email_field = f'<label class="field">邮箱地址<input name="email" type="email" required maxlength="254" value="{e(row["verified_email"] or row["pending_email"] or "")}" placeholder="user@example.com"></label>'
    email_form = _action(target, csrf, 'set_email', '绑定并设为已验证', fields=email_field, primary=True)
    if row['verified_email'] or row['pending_email']:
        email_form += _action(target, csrf, 'clear_email', '清空当前邮箱', destructive=True, small=True)
    advanced += _operation('绑定、修改或清空邮箱', '直接将该邮箱设为已验证状态，跳过邮件验证码步骤。', email_form)
    if not own:
        del_field = f'<label class="field">输入用户名或邮箱以确认删除<input name="confirmation" required maxlength="254" placeholder="{e(row["verified_email"] or row["pending_email"] or row["username"])}"></label>'
        advanced += _operation('删除该用户账号', '永久删除该普通账号及其云端日程和会话（历史订单记录自动解除关联）。',
                               _action(target, csrf, 'delete_account', '确认永久删除', fields=del_field, destructive=True),
                               danger=True)
    else:
        advanced += '<p>' + _short_link('/account/security', '打开自己的安全设置') + '</p>'

    return _admin('users', f'{BRAND_NAME} 用户详情', profile, csrf, base + _feedback(_NOTICES.get(notice)) +
        f'<div class="owner-grid">{account_section}{_section("服务权益", services)}</div>'
        + _section('快捷账号管理（免密直达）', quick_ops + advanced)
        + f'<div class="owner-grid">{_section("应用设备", _devices(target, csrf, devices))}'
        f'{_section("网页登录", _browsers(target, csrf, browsers, identity["session_id"]))}</div>'
        + _section('最近订单', _order_rows(orders) + '<div class="owner-quick">' + _button_link(f'/account/admin/orders?q={uid}', '查看该账号订单') + '</div>')
        + _section('操作历史', _button_link(f'/account/admin/audit?scope=account&q={uid}', '查看账号审计')))


def _order_rows(rows, filters=None):
    body = []
    for row in rows:
        path = _url('/account/admin/orders/' + str(row['checkout_id']), filters)
        retained = row['account_label'] or '账号已解除关联'
        status = row['status']
        badge = _status(_ORDERS[status], 'success' if status == 'paid' else 'warning' if status in billing.UNRESOLVED else 'neutral')
        body.append(f'''<article class="owner-row"><div><strong>{_short_link(path, str(row['period_seconds']//86400) + ' 天云同步')}</strong>
          <p>{e(retained)}　{date(row['created_at'],time=True)}</p><code class="order-id">{row['checkout_id']}</code></div>
          <div class="owner-badges"><strong>¥{amount(row['amount_minor'])}</strong>{badge}</div>{_button_link(path,'详情', small=True)}</article>''')
    return ''.join(body) or '<p class="empty-line">没有匹配的订单。</p>'


def orders(profile, csrf, rows, filters, more, notice=None, summary=None):
    target = '/account/admin/orders'
    head = ('<div class="owner-head">'
            + _heading('付款与售后', '订单管理', '实时向 Waffo 查单、批量清理过期未付订单。')
            + _action('/account/admin/orders/reconcile-expired', csrf, 'reconcile_expired', '一键核对过期订单', primary=True)
            + '</div>')
    msg = summary or _NOTICES.get(notice)
    search = _search(target, filters, '订单号、账号 ID 或邮箱', (('state', '订单状态', _ORDER_STATES),))
    return _admin('orders', f'{BRAND_NAME} 订单管理', profile, csrf, head + _feedback(msg) +
        f'<section class="sheet owner-section">{search}{_order_rows(rows, filters)}{_pages(target, filters, more)}</section>')


def order(profile, csrf, row, refunds, events, filters, may_check, may_close, notice):
    oid = row['checkout_id']
    status = row['status']
    target = _url(f'/account/admin/orders/{oid}', filters)
    path_back = _url('/account/admin/orders', filters)
    owner = _short_link(f'/account/admin/users/{row["account_id"]}', row['account_label'] or str(row['account_id'])) if row['account_id'] else '账号已解除关联'
    interval = date(row['start_at'], time=True) + ' 至 ' + date(row['end_at'], time=True) if row['end_at'] else '未获得时段'
    if row['revoked_at']:
        interval += '，已撤销'
    data = _values((('订单号', f'<code>{oid}</code>'), ('所属账号', owner), ('金额', '¥'+amount(row['amount_minor'])),
        ('状态', _status(_ORDERS[status], 'success' if status == 'paid' else 'warning')),
        ('已购时段', interval), ('创建时间', date(row['created_at'], time=True)),
        ('收银台过期时间', date(row.get('provider_checkout_expires_at'), time=True)),
        ('付款确认', date(row['paid_at'], time=True)),
        ('上次渠道核对', date(row['provider_last_check_at'], time=True)), ('计划再次核对',
         date(row['provider_next_check_at'], time=True) if status in billing.IN_FLIGHT else '无')))
    buttons = []
    if may_check:
        buttons.append(_action(target, csrf, 'reconcile_order', '立即向 Waffo 查单', data={'expected': status}, primary=True))
    if may_close:
        buttons.append(_action(target, csrf, 'close_order', '关闭未付订单', data={'expected': status}, destructive=True))
    if row['account_id']:
        buttons.append(_button_link(f'/account/admin/users/{row["account_id"]}', '打开该用户管理'))
    changes = f'<div class="owner-quick">{"".join(buttons)}</div>' if buttons else ''
    if row['refund_required']:
        changes += '<p class="owner-reason">此订单需要退款核对。只显示渠道验证的退款结果。</p>'
    refund = ''.join(f'<p>{_REFUND_STATES.get(item["status"], "未知")} {item["number"]} 笔，¥{amount(item["amount"])}</p>'
                     for item in refunds) or '<p>没有退款记录。</p>'
    verified = ''.join(f'<p>{_EVENT_STATES.get(item["status"], "未知")} {item["number"]} 条</p>' for item in events)
    audit_link = _button_link(f'/account/admin/audit?scope=order&q={oid}', '查看订单审计')
    return _admin('orders', f'{BRAND_NAME} 订单详情', profile, csrf, _short_link(path_back, '返回订单列表') +
        _heading('订单详情', str(row['period_seconds']//86400)+' 天云同步', '订单入账与已购时段') + _feedback(_NOTICES.get(notice)) +
        f'<div class="owner-grid">{_section("账本记录", data+changes)}{_section("退款及渠道事件", refund+verified+audit_link)}</div>')


def audit(profile, csrf, rows, filters, more):
    path = '/account/admin/audit'
    search = _search(path, filters, '账号、订单 ID 或操作理由',
        (('action', '操作', ACTIONS), ('scope', '对象', {'account': '账号', 'order': '订单'})))
    body = _heading('操作记录', '管理审计', '按对象和操作回溯变更，查看前后状态。')
    return _admin('audit', f'{BRAND_NAME} 管理审计', profile, csrf, body +
        f'<div class="sheet owner-section">{search}{_audit_rows(rows, detailed=True)}{_pages(path, filters, more)}</div>')


def service(profile, csrf, version, settings, config, smtp, offers, inbox, last, migrations, notice=None, summary=None):
    intake = config and config.scope[0] == billing.WAFFO_LIVE_PROVIDER
    offer_names = '、'.join(f'{offer["period_seconds"]//86400} 天 ¥{amount(offer["amount_minor"])}' for offer in offers)
    body = _heading('服务检查', '运行状态', '读取实际生效的运行设置，并一键实时检测支付与邮件通道。')
    msg = (f'{_NOTICES.get(notice, "")} {summary}'.strip() if notice and summary else summary or _NOTICES.get(notice))
    availability = _values((('数据库', _status('可连接', 'success')), ('API 版本', e(version)),
        ('部署模式', '官方托管'), ('用户可自助注册', '是' if settings.registration_enabled else '否'),
        ('邮件验证通道', '已配置' if smtp else '未配置'),
        ('每账号设备数', str(settings.max_devices)), ('云端日程用量上限', f'{settings.storage_bytes//1048576} MiB')))
    smtp_btn = '<div class="owner-quick">' + _action('/account/admin/service/check-smtp', csrf, 'check_smtp', '测试 SMTP 邮件连通') + '</div>'
    payment = _values((('微信单次购买', e(offer_names) if offer_names else '暂停新购或未配置'),
        ('支付事件 Webhook', '已启用' if intake else '未启用'), ('待核对订单', str(inbox['processing'])),
        ('最近核对', date(last, time=True))))
    pay_btns = ('<div class="owner-quick">'
                + _action('/account/admin/service/check-waffo', csrf, 'check_waffo', '实时检测 Waffo 收银台与商品', primary=True)
                + _action('/account/admin/orders/reconcile-expired', csrf, 'reconcile_expired', '清理过期未付订单', data={'return_to': 'service'})
                + _button_link('/account/admin/orders?state=in_flight', '查看待核对订单')
                + '</div>')
    ledger = ''.join(f'<div class="audit-row"><code>{e(row["migration_id"])}</code><time>{date(row["applied_at"],time=True)}</time></div>'
                     for row in migrations)
    return _admin('service', f'{BRAND_NAME} 运行状态', profile, csrf, body + _feedback(msg) +
        f'<div class="owner-grid">{_section("账号与数据库", availability + smtp_btn)}{_section("收款与核对", payment + pay_btns)}</div>'
        + _section('最近应用的数据库迁移', ledger))
