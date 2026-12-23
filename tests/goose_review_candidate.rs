//! Review-only acceptance for the actual eSheep parser and player.
use diypets::deskpet_state::{DeskpetState, DeskpetStateId};
use diypets::deskpet_xml::DeskpetPack;

pub fn verify_goose(xml: &str) {
    let pack = DeskpetPack::parse(xml).expect("production eSheep parser rejected the review pack");
    assert_eq!(
        (pack.tiles_x, pack.tiles_y, pack.tile_w, pack.tile_h),
        (7, 4, 128, 128)
    );
    assert_eq!(pack.ground_y, 116);
    assert_eq!(pack.frames.len(), 28);
    assert_eq!(pack.animations.len(), 10);
    let expected = [
        ("1", 0..6, 140),
        ("20", 6..10, 140),
        ("13", 10..14, 320),
        ("12", 14..17, 280),
        ("7", 17..21, 140),
        ("5", 21..24, 100),
        ("9", 24..28, 100),
        ("10", 24..28, 160),
    ];
    for (id, ids, interval) in expected {
        let a = &pack.animations[id];
        assert_eq!(a.sequence, ids.collect::<Vec<u32>>());
        assert_eq!((a.start_interval, a.end_interval), (interval, interval));
    }
    assert_eq!(pack.animations["7"].action, "flip");
    assert!(
        !pack.animations.contains_key("19"),
        "biped is not authored to climb"
    );
    for a in pack.animations.values() {
        assert!(a.sequence.iter().all(|&i| (i as usize) < pack.frames.len()));
        for n in a.next.iter().chain(&a.next_border).chain(&a.next_gravity) {
            assert!(pack.animations.contains_key(&n.animation_id));
        }
    }
    for (i, pix) in pack.frames.iter().enumerate() {
        assert_eq!(pix.len(), 16384);
        for j in [0, 127, 16256, 16383] {
            assert_eq!(pix[j], 0);
        }
        assert!(pix.iter().all(|p| matches!(p >> 24, 0 | 255)));
        let ymax = pix.iter().rposition(|p| p >> 24 != 0).expect("blank frame") / 128 + 1;
        if !(21..24).contains(&i) {
            assert_eq!(ymax, 116, "ground contact frame {i}");
        } else {
            assert!(ymax < 116, "airborne frame {i}");
        }
    }

    let mut s = DeskpetState::new_for_screen(pack, 800.0, 600.0);
    assert_eq!(s.current_anim_id, "1");
    assert_eq!((s.x, s.y, s.ground_height()), (400.0, 484.0, 116.0));
    s.walk_speed = 5;
    let floor = s.y;
    let end = 800.0;
    // Production clamps each individual tick to 100ms; model display ticks,
    // not a single oversized jump that silently loses elapsed time.
    let step = |s: &mut DeskpetState, ms: u64| {
        for _ in 0..(ms / 10) {
            s.tick(10, floor, end);
        }
    };
    for i in 0..6 {
        assert_eq!(s.current_frame(), Some(i));
        step(&mut s, 140);
    }
    assert_eq!(s.current_frame(), Some(0));
    assert!(s.x < 400.0);

    // The spoken-looking gesture never calls anything outside the state engine
    // and must not translate the body (no automatic mischief or input).
    let before = (s.x, s.y);
    s.set_state(DeskpetStateId::Custom("20".into()));
    for i in 6..10 {
        assert_eq!(s.current_frame(), Some(i));
        step(&mut s, 140);
        assert_eq!((s.x, s.y), before);
    }
    assert_eq!(s.current_anim_id, "1");

    s.x = 0.0;
    assert!(s.is_moving_left);
    s.tick(10, floor, end);
    assert_eq!(s.current_anim_id, "7");
    for i in 17..21 {
        assert_eq!(s.current_frame(), Some(i));
        assert!(s.is_moving_left);
        step(&mut s, if i == 17 { 130 } else { 140 });
    }
    assert_eq!(s.current_anim_id, "1");
    assert!(!s.is_moving_left);
    step(&mut s, 140);
    assert!(s.x > 0.0);

    for (state, id, first) in [("idle", "12", 14), ("sleep", "13", 10)] {
        s.set_state(DeskpetStateId::Custom(state.into()));
        assert_eq!(s.current_anim_id, id);
        assert_eq!(s.current_frame(), Some(first));
    }

    s.x = 340.0;
    s.y = floor - 90.0;
    s.release_drag(0.0, 0.0, 20);
    assert_eq!(s.current_anim_id, "5");
    assert_eq!(s.current_frame(), Some(21));
    for _ in 0..40 {
        if s.current_anim_id == "9" {
            break;
        }
        s.tick(100, floor, end);
    }
    assert_eq!(s.current_anim_id, "9");
    assert_eq!(s.y, floor);
    assert_eq!(s.current_frame(), Some(24));
    for _ in 0..4 {
        s.tick(100, floor, end);
    }
    assert_eq!(s.current_anim_id, "1");

    s.y = floor - 100.0;
    s.release_drag(0.0, 120.0, 10);
    assert!(s.is_tossing);
    for _ in 0..10 {
        if s.current_anim_id == "10" {
            break;
        }
        s.tick(40, floor, end);
    }
    assert_eq!(s.current_anim_id, "10");
    assert_eq!(s.y, floor);
    assert!(!s.is_tossing);
    for _ in 0..4 {
        step(&mut s, 160);
    }
    assert_eq!(s.current_anim_id, "1");
}

#[test]
#[ignore = "review-only pack; select generated XML using DIYPETS_GOOSE_REVIEW_XML"]
fn goose_pack_production_parser_and_player() {
    let path = std::env::var_os("DIYPETS_GOOSE_REVIEW_XML").expect("path to candidate deskpet.xml");
    verify_goose(&std::fs::read_to_string(path).expect("read candidate XML"));
}
