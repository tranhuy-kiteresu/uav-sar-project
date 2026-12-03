"""Shared playback controls for simulated UAV routes."""
from time import monotonic
from collections.abc import Callable

import streamlit as st


REPLAY_DURATION_S = 10.0
FRAME_INTERVAL_S = 0.25


def start_playback(key: str, *, autoplay: bool = True) -> None:
    """Reset the cursor and optionally start the timer on the first frame."""
    st.session_state[f"{key}_cursor"]=0
    st.session_state[f"{key}_started"]=0.0 if autoplay else None


def show_playback(render: Callable[..., None], key: str, *args: object) -> None:
    """Refresh only the replay panel while the route is playing."""
    playing=st.session_state.get(f"{key}_started") is not None
    st.fragment(render,run_every=FRAME_INTERVAL_S if playing else None)(key,*args)


def playback_position(key: str, end: int, *, return_index: int | None = None) -> tuple[int,int]:
    """Render the controls and return the current and preceding frame indices."""
    if not end:
        return 0,-1
    step_key=f"{key}_cursor"
    play_key=f"{key}_started"
    index=st.session_state.get(step_key,0)
    previous=index-1
    started=st.session_state.get(play_key)
    playing=started is not None
    if playing:
        now=monotonic()
        if started==0.0:
            started=st.session_state[play_key]=now
        progress=min(1.0,(now-started)/REPLAY_DURATION_S)
        next_index=int(progress*end)
        if next_index>index:
            previous=index
        index=st.session_state[step_key]=next_index
        if progress==1.0:
            st.session_state[play_key]=None
            st.rerun()

    jumps=[
        ("Về đầu",0,index==0),
        ("← Bước trước",max(0,index-1),index==0),
        ("Bước tiếp →",min(end,index+1),index==end),
    ]
    if return_index is not None:
        jumps.append(("Bắt đầu quay về",return_index,index==return_index))
    jumps.append(("Đến kết thúc",end,index==end))
    play,*columns=st.columns([2]+[1]*len(jumps))
    if playing:
        if play.button("Tạm dừng",key=f"{key}_pause",width="stretch"):
            st.session_state[play_key]=None
            st.rerun()
    elif play.button("Phát lại từ đầu (~10 giây)",key=f"{key}_play",type="primary",width="stretch"):
        start_playback(key)
        st.rerun()
    for col,(label,target,disabled) in zip(columns,jumps):
        col.button(label,key=f"{key}_{label}",on_click=st.session_state.__setitem__,
                   args=(step_key,target),disabled=playing or disabled,width="stretch")
    st.progress(index/end,text=f"Mốc {index+1}/{end+1}")
    return index,previous
