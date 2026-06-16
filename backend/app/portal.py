PORTAL_HTML = """<!doctype html>
<html><head><title>PG&E Customer Portal (Sandbox)</title>
<style>body{font-family:Arial;max-width:680px;margin:40px auto;color:#222}
.bill{border:1px solid #ccc;padding:16px;margin:12px 0;border-radius:8px}
.pay-btn{background:#0a66c2;color:#fff;border:0;padding:10px 18px;border-radius:6px;cursor:pointer}
.confirmation-code{font-size:20px;font-weight:bold;color:#0a7d32;margin-top:16px}
input{display:block;margin:8px 0;padding:8px;width:240px}</style></head>
<body>
<h2>Utility Sandbox Portal</h2>
<div id="login">
<input id="username" placeholder="Username">
<input id="password" type="password" placeholder="Password">
<button id="login-btn" onclick="login()">Sign in</button>
</div>
<div id="bills" style="display:none"></div>
<div class="confirmation-code" style="display:none"></div>
<script>
const billId = new URLSearchParams(location.search).get('bill') || 'demo-bill';
function login(){
  document.getElementById('login').style.display='none';
  const b=document.getElementById('bills');
  b.style.display='block';
  b.innerHTML=`<div class="bill" data-bill-id="${billId}"><h3>Electricity Statement</h3><p>Amount due shown in your bank app.</p><button class="pay-btn" onclick="pay()">Pay now</button></div>`;
}
function pay(){
  const c=document.querySelector('.confirmation-code');
  setTimeout(()=>{c.style.display='block';c.textContent='WEB-'+Math.random().toString(36).slice(2,10).toUpperCase();},600);
}
</script></body></html>"""
