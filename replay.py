"""O'yinni serverda qayta o'ynab, ballni hisoblaydi. index.html dagi fizika bilan bir xil."""

W, BIRD_X, BIRD_R = 360, 360 * 0.3, 12
GRAVITY, FLAP_POWER = 0.45, -7.5
PIPE_GAP, PIPE_WIDTH, SPACING = 155, 62, 240
MAX_FRAMES = 200_000


def mulberry32(seed):
    state = seed & 0xFFFFFFFF

    def rnd():
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((state ^ (state >> 15)) * (state | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) / 4294967296

    return rnd


def simulate(seed, h, taps):
    """(ball, kadrlar soni) qaytaradi; ma'lumot noto'g'ri bo'lsa None."""
    if type(h) not in (int, float) or not 500 <= h <= 1100:
        return None
    if not isinstance(taps, list) or not 0 < len(taps) <= 20000:
        return None
    if any(type(t) is not int for t in taps) or taps != sorted(taps) or taps[0] != 0:
        return None
    rnd = mulberry32(seed)
    y, vy, score, frame, i, pipes, dead = h / 2, 0, 0, 0, 0, [], False
    while not dead and frame < MAX_FRAMES:
        while i < len(taps) and taps[i] == frame:
            vy, i = FLAP_POWER, i + 1
        frame += 1
        vy += GRAVITY
        y += vy
        speed = min(3.5, 2.0 + (score // 10) * 0.25)
        if not pipes or pipes[-1][0] <= W - SPACING:
            pipes.append([W, 60 + rnd() * (h - PIPE_GAP - 60 * 2), False])
        for k in range(len(pipes) - 1, -1, -1):
            p = pipes[k]
            p[0] -= speed
            x, top = p[0], p[1]
            if not p[2] and x + PIPE_WIDTH < BIRD_X:
                p[2] = True
                score += 1
            if x < -PIPE_WIDTH:
                del pipes[k]
            if (BIRD_X + BIRD_R > x and BIRD_X - BIRD_R < x + PIPE_WIDTH
                    and (y - BIRD_R < top or y + BIRD_R > top + PIPE_GAP)):
                dead = True
        if y + BIRD_R > h or y - BIRD_R < 0:
            dead = True
    if not dead or i != len(taps):
        return None
    return score, frame
