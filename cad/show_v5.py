"""Build the v5 models for the CAD viewer and print one link per model (engine under a memory cap, see cad/view_v4.sh):
    pod_v5_closeup          camera pod + lock key + XIAO stack (the wiggle fixes, the lock)
    head_v5_speaker_view    rear cap with the speaker bay, speaker, display plate and board
    lumi_v5_interior        the interior with the electronics
    lumi_v5_grouped         every part in place, grouped outer_shell / inner_frame / electronics (never snapshot it whole)
"""
import head_v5 as v

if __name__ == "__main__":
    v.pod_v5_closeup()
    v.head_v5_speaker_view()
    v.lumi_v5_interior()
    v.lumi_v5_grouped()
