<script lang="ts">
export default {}
</script>
<style>
page{--bg:#f8f7f3;--paper:#fffefa;--ink:#282b27;--muted:#697169;--line:#dedfd8;--brand:#596e5d;--brand-deep:#304a3e;--soft:#e5eae2;--accent:#ae795c;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.65}
button::after,uni-button::after{content:none!important;border:0!important}button{cursor:pointer;transition:transform .24s cubic-bezier(.2,.8,.2,1),background-color .24s ease,box-shadow .24s ease,opacity .24s ease}button:active:not([disabled]){transform:scale(.975)}button[disabled]{opacity:.55}button:focus-visible,input:focus-visible,textarea:focus-visible{outline:2px solid #34574a;outline-offset:3px}
.soft-card{background:rgba(255,254,250,.9);border:1px solid rgba(255,255,255,.95);border-radius:24px;box-shadow:0 12px 34px rgba(48,74,62,.07)}
.page-shell{box-sizing:border-box;max-width:1320px;min-height:100vh;margin:0 auto;padding:106px clamp(18px,5vw,76px) 100px}
.section-heading{font-size:clamp(28px,2.8vw,38px);font-weight:560;line-height:1.25;letter-spacing:-.035em}.eyebrow{font-size:10px;font-weight:700;letter-spacing:.16em;color:var(--brand)}.muted{color:var(--muted)}.notice{padding:42px 22px;color:var(--muted);text-align:center;line-height:1.7}.retry{margin-top:18px;padding:10px 22px;border:1px solid var(--line);border-radius:12px;background:var(--paper);color:var(--brand-deep);font-size:13px}.rise{animation:rise .55s cubic-bezier(.2,.75,.2,1) both}@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
@media(max-width:700px){.page-shell{padding:24px 18px calc(110px + env(safe-area-inset-bottom))}.section-heading{font-size:28px}}
@media(hover:hover){button:not([disabled]):hover{transform:translateY(-2px)}}@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
</style>
