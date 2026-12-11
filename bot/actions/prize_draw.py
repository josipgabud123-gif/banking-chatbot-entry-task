import json
import time

from core.actions_sdk import ActionInput, ActionResult, get_redis_client, run_action


def resolve_user_key(user) -> str | None:
    if user.is_anonymous:
        return None
    return user.user_id or user.username or None


def find_user_slot(raw_slots: list, user_key: str):
    for index, raw in enumerate(raw_slots):
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if data.get("user") == user_key:
            return index + 1, data.get("at")
    return None


def result(outcome: str, message: str, prizes_total: int, **extra) -> ActionResult:
    variables = {
        "outcome": outcome,
        "user_key": None,
        "position": None,
        "prize": None,
        "claimed_at": None,
        "prizes_total": prizes_total,
    }
    variables.update(extra)

    return ActionResult(
        ok=outcome not in {"error"},
        variables=variables,
        assistant_message_override=message,
    )


def handle(action_input: ActionInput) -> ActionResult:
    config = action_input.config
    prefix = str(config.get("key_prefix", "prize_draw:v1"))
    prizes = [str(p) for p in config.get("prizes", [])]
    lock_ttl = int(config.get("lock_ttl_seconds", 10))

    user_key = resolve_user_key(action_input.user)

    if user_key is None:
        return result(
            "anonymous",
            "Only identified users can enter the prize draw. Please start a "
            "conversation as a known user and try again.",
            len(prizes),
        )

    if not prizes:
        return result("error", "The prize draw is not configured correctly.", 0)

    client = get_redis_client()
    lock_key = f"{prefix}:lock:{user_key}"
    slot_keys = [f"{prefix}:slot:{i}" for i in range(1, len(prizes) + 1)]

    lock_acquired = client.set(lock_key, "1", nx=True, ex=lock_ttl)

    try:
        raw_slots = client.mget(slot_keys)

        held = find_user_slot(raw_slots, user_key)
        if held is not None:
            position, claimed_at = held
            return result(
                "already_won",
                f"You have already entered this prize draw. You were entry number "
                f"{position} and you won: {prizes[position - 1]}. "
                "Each user can enter only once.",
                len(prizes),
                user_key=user_key,
                position=position,
                prize=prizes[position - 1],
                claimed_at=claimed_at,
            )

        if not lock_acquired:
            return result(
                "in_progress",
                "Your entry is already being processed. Please try again in a moment.",
                len(prizes),
                user_key=user_key,
            )

        claimed_at = time.time()
        payload = json.dumps({"user": user_key, "at": claimed_at})

        for index, raw in enumerate(raw_slots):
            if raw is not None:
                continue
            if client.set(slot_keys[index], payload, nx=True):
                position = index + 1
                return result(
                    "won",
                    f"Congratulations! You are entry number {position} and you won: "
                    f"{prizes[index]}.",
                    len(prizes),
                    user_key=user_key,
                    position=position,
                    prize=prizes[index],
                    claimed_at=claimed_at,
                )

        return result(
            "exhausted",
            "All prizes in this draw have already been awarded. "
            "Thank you for your interest.",
            len(prizes),
            user_key=user_key,
        )

    finally:
        if lock_acquired:
            client.delete(lock_key)


if __name__ == "__main__":
    run_action(handle)