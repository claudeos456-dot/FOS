/** Tiny calculator for the launcher search box (no eval). Returns a number or null. */
export function calculate(text) {
    const src = text.replace(/\s+/g, '').replace(/×/g, '*').replace(/÷/g, '/');
    if (!/\d/.test(src) || !/[-+*/%^]/.test(src.slice(1)) || src.length > 80)
        return null;
    let i = 0;
    const eat = c => src[i] === c && ++i > 0;
    const primary = () => {
        if (eat('-'))
            return -power();
        if (eat('+'))
            return power();
        if (eat('(')) {
            const v = sum();
            if (!eat(')'))
                throw new Error('unclosed');
            return v;
        }
        const m = /^(\d+\.?\d*|\.\d+)/.exec(src.slice(i));
        if (!m)
            throw new Error('number expected');
        i += m[0].length;
        return Number(m[0]);
    };
    const power = () => {
        const v = primary();
        return eat('^') ? v ** power() : v;
    };
    const product = () => {
        let v = power();
        for (;;) {
            if (eat('*'))
                v *= power();
            else if (eat('/'))
                v /= power();
            else if (eat('%'))
                v %= power();
            else
                return v;
        }
    };
    const sum = () => {
        let v = product();
        for (;;) {
            if (eat('+'))
                v += product();
            else if (eat('-'))
                v -= product();
            else
                return v;
        }
    };
    try {
        const v = sum();
        return i === src.length && Number.isFinite(v) ? Number(v.toPrecision(12)) : null;
    } catch {
        return null;
    }
}
