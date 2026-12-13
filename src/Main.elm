port module Main exposing (main)

import Browser
import Browser.Events
import Char
import Browser.Navigation as Nav
import Dict exposing (Dict)
import Html exposing (Html, a, button, div, footer, h1, h2, header, input, label, main_, p, span, text)
import Html.Attributes as A exposing (checked, class, href, placeholder, target, type_, value)
import Html.Events exposing (onCheck, onClick, onInput, onMouseLeave, onMouseOver)
import Http
import Json.Decode as D exposing (Decoder)
import Process
import Set exposing (Set)
import Svg exposing (Svg, circle, g, line, rect, svg, text_, tspan)
import Svg.Keyed
import Svg.Attributes as SA
import Svg.Events as SE
import Task
import Url exposing (Url)
import Url.Builder as UB


{-| Copy the current page URL (already kept in sync with the selection via
replaceUrl) to the clipboard. Handled in index.html.
-}
port copyLink : () -> Cmd msg



-- MODEL ----------------------------------------------------------------------


type alias Source =
    { name : Maybe String
    , url : Maybe String
    , publisher : Maybe String
    }


type alias Risk =
    { slug : String
    , name : String
    , description : Maybe String
    , category : String
    , micromorts : Float
    , exposure : String
    , exposureDetail : Maybe String
    , population : Maybe String
    , region : Maybe String
    , year : Maybe Int
    , originalValue : Maybe String
    , originalUnit : Maybe String
    , confidence : Maybe String
    , notes : Maybe String
    , source : Source
    , tags : List String
    }


type alias Model =
    { state : LoadState
    , key : Nav.Key
    , path : String
    , query : String
    , categoryFilter : Set String
    , exposureFilter : Set String
    , hovered : Maybe String
    , selected : Set String
    , anchor : Maybe String
    , userSelected : Bool
    , linkCopied : Bool
    , scale : Scale
    , collapsedGroups : Set String
    , windowWidth : Int
    }


type Scale
    = Linear
    | Log


type LoadState
    = Loading
    | Failed String
    | Loaded (List Risk)


init : Int -> Url -> Nav.Key -> ( Model, Cmd Msg )
init initialWidth url key =
    let
        p =
            parseUrl url
    in
    ( { state = Loading
      , key = key
      , path = url.path
      , query = p.query
      , categoryFilter = p.categories
      , exposureFilter = p.exposures
      , hovered = Nothing
      , selected = p.selected
      , anchor = Nothing
      , userSelected = not (Set.isEmpty p.selected)
      , linkCopied = False
      , scale = p.scale
      , collapsedGroups = Set.fromList (List.map Tuple.first categoryGroups)
      , windowWidth = initialWidth
      }
    , Http.get
        { url = "data.json"
        , expect = Http.expectJson GotData payloadDecoder
        }
    )


type alias UrlParams =
    { query : String
    , categories : Set String
    , exposures : Set String
    , scale : Scale
    , selected : Set String
    }


parseUrl : Url -> UrlParams
parseUrl url =
    let
        pairs : Dict String String
        pairs =
            url.query
                |> Maybe.withDefault ""
                |> String.split "&"
                |> List.filterMap parsePair
                |> Dict.fromList

        getSet key =
            case Dict.get key pairs of
                Just raw ->
                    raw
                        |> String.split ","
                        |> List.filter (not << String.isEmpty)
                        |> Set.fromList

                Nothing ->
                    Set.empty
    in
    { query = Dict.get "q" pairs |> Maybe.withDefault ""
    , categories = getSet "cat"
    , exposures = getSet "exp"
    , scale =
        if Dict.get "scale" pairs == Just "linear" then
            Linear

        else
            Log
    , selected = getSet "sel"
    }


parsePair : String -> Maybe ( String, String )
parsePair s =
    case String.split "=" s of
        [ k, v ] ->
            case Url.percentDecode v of
                Just decoded ->
                    Just ( k, decoded )

                Nothing ->
                    Nothing

        _ ->
            Nothing


buildUrl : Model -> String
buildUrl m =
    let
        joined s =
            s |> Set.toList |> String.join ","

        params =
            List.filterMap identity
                [ if String.isEmpty m.query then
                    Nothing

                  else
                    Just (UB.string "q" m.query)
                , if Set.isEmpty m.categoryFilter then
                    Nothing

                  else
                    Just (UB.string "cat" (joined m.categoryFilter))
                , if Set.isEmpty m.exposureFilter then
                    Nothing

                  else
                    Just (UB.string "exp" (joined m.exposureFilter))
                , if m.scale == Linear then
                    Just (UB.string "scale" "linear")

                  else
                    Nothing
                , if m.userSelected && not (Set.isEmpty m.selected) then
                    Just (UB.string "sel" (joined m.selected))

                  else
                    Nothing
                ]

    in
    m.path ++ UB.toQuery params


syncUrl : Model -> Cmd Msg
syncUrl m =
    Nav.replaceUrl m.key (buildUrl m)



-- DECODERS -------------------------------------------------------------------


payloadDecoder : Decoder (List Risk)
payloadDecoder =
    D.field "risks" (D.list riskDecoder)


nullable : String -> Decoder a -> Decoder (Maybe a)
nullable name dec =
    D.field name (D.nullable dec)


riskDecoder : Decoder Risk
riskDecoder =
    D.map8 Risk
        (D.field "slug" D.string)
        (D.field "name" D.string)
        (nullable "description" D.string)
        (D.field "category" D.string)
        (D.field "micromorts" D.float)
        (D.field "exposure" D.string)
        (nullable "exposureDetail" D.string)
        (nullable "population" D.string)
        |> andMap (nullable "region" D.string)
        |> andMap (nullable "year" D.int)
        |> andMap (nullable "originalValue" D.string)
        |> andMap (nullable "originalUnit" D.string)
        |> andMap (nullable "confidence" D.string)
        |> andMap (nullable "notes" D.string)
        |> andMap (D.field "source" sourceDecoder)
        |> andMap (D.field "tags" (D.list D.string))


andMap : Decoder a -> Decoder (a -> b) -> Decoder b
andMap =
    D.map2 (|>)


sourceDecoder : Decoder Source
sourceDecoder =
    D.map3 Source
        (D.maybe (D.field "name" D.string))
        (D.maybe (D.field "url" D.string))
        (D.maybe (D.field "publisher" D.string))



-- UPDATE ---------------------------------------------------------------------


type Msg
    = GotData (Result Http.Error (List Risk))
    | QueryChanged String
    | ToggleCategory String Bool
    | ToggleCategoryGroup (List String) Bool
    | ToggleExposure String Bool
    | Hover (Maybe String)
    | SelectClick String ClickKind
    | Deselect String
    | ClearSelection
    | CopyLink
    | LinkCopiedReset
    | ClearFilters
    | SetScale Scale
    | ToggleGroup String
    | UrlChanged Url
    | LinkClicked Browser.UrlRequest
    | WindowResized Int


{-| How a dot click modifies the selection, derived from modifier keys:
plain replaces, Cmd/Ctrl toggles one, Shift selects a value range.
-}
type ClickKind
    = Plain
    | Toggle
    | Range


update : Msg -> Model -> ( Model, Cmd Msg )
update msg model =
    case msg of
        GotData (Ok rs) ->
            let
                sel =
                    if model.userSelected then
                        model.selected

                    else
                        defaultSelection rs
                            |> Maybe.map Set.singleton
                            |> Maybe.withDefault Set.empty

                m2 =
                    { model
                        | state = Loaded rs
                        , selected = sel
                        , anchor = Set.toList sel |> List.head
                    }
            in
            ( m2, Cmd.none )

        GotData (Err e) ->
            ( { model | state = Failed (httpError e) }, Cmd.none )

        QueryChanged q ->
            withUrl { model | query = q }

        ToggleCategory c on ->
            withUrl
                { model
                    | categoryFilter =
                        if on then
                            Set.insert c model.categoryFilter

                        else
                            Set.remove c model.categoryFilter
                }

        ToggleCategoryGroup cats on ->
            withUrl
                { model
                    | categoryFilter =
                        if on then
                            List.foldl Set.insert model.categoryFilter cats

                        else
                            List.foldl Set.remove model.categoryFilter cats
                }

        ToggleExposure e on ->
            withUrl
                { model
                    | exposureFilter =
                        if on then
                            Set.insert e model.exposureFilter

                        else
                            Set.remove e model.exposureFilter
                }

        Hover slug ->
            ( { model | hovered = slug }, Cmd.none )

        SelectClick slug kind ->
            let
                risks =
                    case model.state of
                        Loaded rs ->
                            rs

                        _ ->
                            []

                ( selected, anchor ) =
                    case kind of
                        Plain ->
                            ( Set.singleton slug, Just slug )

                        Toggle ->
                            ( if Set.member slug model.selected then
                                Set.remove slug model.selected

                              else
                                Set.insert slug model.selected
                            , Just slug
                            )

                        Range ->
                            ( rangeSelect model risks slug
                            , model.anchor |> orElse (Just slug)
                            )
            in
            withUrl
                { model
                    | selected = selected
                    , anchor = anchor
                    , userSelected = True
                    , linkCopied = False
                }

        Deselect slug ->
            withUrl
                { model
                    | selected = Set.remove slug model.selected
                    , userSelected = True
                    , linkCopied = False
                }

        ClearSelection ->
            withUrl
                { model
                    | selected = Set.empty
                    , anchor = Nothing
                    , userSelected = True
                    , linkCopied = False
                }

        CopyLink ->
            ( { model | linkCopied = True }
            , Cmd.batch
                [ copyLink ()
                , Task.perform (\_ -> LinkCopiedReset) (Process.sleep 1500)
                ]
            )

        LinkCopiedReset ->
            ( { model | linkCopied = False }, Cmd.none )

        ClearFilters ->
            withUrl
                { model
                    | query = ""
                    , categoryFilter = Set.empty
                    , exposureFilter = Set.empty
                }

        SetScale s ->
            withUrl { model | scale = s }

        ToggleGroup g ->
            ( { model
                | collapsedGroups =
                    if Set.member g model.collapsedGroups then
                        Set.remove g model.collapsedGroups

                    else
                        Set.insert g model.collapsedGroups
              }
            , Cmd.none
            )

        UrlChanged _ ->
            ( model, Cmd.none )

        LinkClicked req ->
            case req of
                Browser.Internal _ ->
                    ( model, Cmd.none )

                Browser.External href ->
                    ( model, Nav.load href )

        WindowResized w ->
            ( { model | windowWidth = w }, Cmd.none )


withUrl : Model -> ( Model, Cmd Msg )
withUrl m =
    ( m, syncUrl m )


{-| Shift-click selects every currently-visible risk whose value lies in the
band between the anchor dot and the clicked dot (inclusive) — a contiguous
range on the micromort axis, which is the natural reading of "range" here.
-}
rangeSelect : Model -> List Risk -> String -> Set String
rangeSelect model risks targetSlug =
    let
        valueOf slug =
            findBy slug risks |> Maybe.map .micromorts
    in
    case Maybe.andThen valueOf model.anchor of
        Nothing ->
            Set.singleton targetSlug

        Just anchorVal ->
            case valueOf targetSlug of
                Nothing ->
                    Set.singleton targetSlug

                Just targetVal ->
                    let
                        lo =
                            min anchorVal targetVal

                        hi =
                            max anchorVal targetVal
                    in
                    applyFilters model risks
                        |> List.filter (\r -> r.micromorts >= lo && r.micromorts <= hi)
                        |> List.map .slug
                        |> Set.fromList


orElse : Maybe a -> Maybe a -> Maybe a
orElse fallback primary =
    case primary of
        Just _ ->
            primary

        Nothing ->
            fallback


defaultSelection : List Risk -> Maybe String
defaultSelection rs =
    let
        preferred =
            [ "wiki:baseline-all-causes-us-day"
            , "wiki:baseline-all-causes-eaw-day"
            , "background-mortality-uk-avg-day"
            ]

        findSlug slug =
            List.filter (\r -> r.slug == slug) rs
                |> List.head
                |> Maybe.map .slug
    in
    preferred
        |> List.filterMap findSlug
        |> List.head


httpError : Http.Error -> String
httpError e =
    case e of
        Http.BadUrl u ->
            "bad url: " ++ u

        Http.Timeout ->
            "request timed out"

        Http.NetworkError ->
            "network error"

        Http.BadStatus s ->
            "HTTP " ++ String.fromInt s

        Http.BadBody b ->
            "bad body: " ++ b



-- VIEW -----------------------------------------------------------------------


view : Model -> Html Msg
view model =
    main_ [ class "app" ]
        [ header [ class "topbar" ]
            [ h1 [] [ text "Micromort risk visualizer" ]
            , p [ class "subtitle" ]
                [ text "1 micromort = a one-in-a-million chance of death. "
                , text "Every entry has been normalized to micromorts; click a dot for details."
                ]
            ]
        , case model.state of
            Loading ->
                div [ class "placeholder" ] [ text "loading data…" ]

            Failed e ->
                div [ class "placeholder error" ]
                    [ text ("Couldn't load data.json: " ++ e) ]

            Loaded risks ->
                viewLoaded model risks
        , footer [ class "footer" ]
            [ text "Sources: Wikipedia (Micromort), NHTSA FARS, CDC NCHS, BLS CFOI, Howard 1979, Blastland & Spiegelhalter."
            ]
        ]


viewLoaded : Model -> List Risk -> Html Msg
viewLoaded model risks =
    let
        allExposures =
            uniqueSorted (List.map .exposure risks)

        filtered =
            applyFilters model risks

        filtersActive =
            not (String.isEmpty model.query)
                || not (Set.isEmpty model.categoryFilter)
                || not (Set.isEmpty model.exposureFilter)

        total =
            List.length risks
    in
    div [ class "layout" ]
        [ div [ class "toolbar" ]
            [ input
                [ type_ "search"
                , placeholder ("Search " ++ formatInt total ++ " risks…")
                , value model.query
                , onInput QueryChanged
                , class "search"
                ]
                []
            , inlineFilter "Exposure" model.exposureFilter ToggleExposure allExposures
            , if filtersActive then
                span [ class "count" ]
                    [ text (formatInt (List.length filtered) ++ " of " ++ formatInt total ++ " shown") ]

              else
                text ""
            , div [ class "toolbar-actions" ]
                [ if filtersActive then
                    button [ class "clear", onClick ClearFilters ] [ text "Clear filters" ]

                  else
                    text ""
                , scaleToggle model.scale
                , button [ class "share", onClick CopyLink ]
                    [ text
                        (if model.linkCopied then
                            "Copied!"

                         else
                            "Copy link"
                        )
                    ]
                ]
            ]
        , div [ class "content" ]
            [ chart model risks filtered
            , detailPanel model risks
            ]
        ]


scaleToggle : Scale -> Html Msg
scaleToggle current =
    div [ class "scale-toggle" ]
        [ span [ class "inline-filter-label" ] [ text "Scale" ]
        , div [ class "seg" ]
            [ button
                [ class
                    ("seg-btn"
                        ++ (if current == Linear then
                                " active"

                            else
                                ""
                           )
                    )
                , onClick (SetScale Linear)
                ]
                [ text "linear" ]
            , button
                [ class
                    ("seg-btn"
                        ++ (if current == Log then
                                " active"

                            else
                                ""
                           )
                    )
                , onClick (SetScale Log)
                ]
                [ text "log" ]
            ]
        ]


inlineFilter : String -> Set String -> (String -> Bool -> Msg) -> List String -> Html Msg
inlineFilter title selected toMsg options =
    div [ class "inline-filter" ]
        [ span [ class "inline-filter-label" ] [ text title ]
        , div [ class "inline-filter-options" ]
            (List.map (filterChip selected toMsg) options)
        ]


filterChip : Set String -> (String -> Bool -> Msg) -> String -> Html Msg
filterChip selected toMsg opt =
    let
        isOn =
            Set.member opt selected
    in
    label
        [ class
            ("chip"
                ++ (if isOn then
                        " on"

                    else
                        ""
                   )
            )
        ]
        [ input
            [ type_ "checkbox"
            , checked isOn
            , onCheck (toMsg opt)
            ]
            []
        , text (String.replace "_" " " opt)
        ]


{-| Build a CSS class name from a category. Replaces spaces with dashes so
multi-word categories like "martial arts" don't get split into two classes.
-}
catClass : String -> String
catClass cat =
    "cat-" ++ String.replace " " "-" cat


groupClass : String -> String
groupClass g =
    "group-" ++ String.toLower (String.replace " " "-" (String.replace "&" "and" g))


{-| Hierarchical grouping for the category filter sidebar. Each category
belongs to exactly one parent group. Categories present in the data but
not listed here fall through to an "Other" section so they remain visible.
-}
categoryGroups : List ( String, List String )
categoryGroups =
    [ ( "Baselines"
      , [ "baseline today", "baseline 1700s", "baseline 1800s", "baseline 1900s", "baseline hunter-gatherer" ]
      )
    , ( "Health"
      , [ "disease", "cancer", "cardiovascular", "infectious", "pandemic"
        , "childbirth", "pediatric", "surgery", "medical", "vaccine"
        , "vaccine-preventable", "radiation"
        ]
      )
    , ( "Lifestyle"
      , [ "lifestyle", "drugs", "food" ]
      )
    , ( "Sports"
      , [ "sports", "martial arts", "climbing", "motor sport", "parachute", "activity" ]
      )
    , ( "Transport"
      , [ "transport", "aviation", "space" ]
      )
    , ( "Hazards"
      , [ "environmental", "weather", "animal", "pollution", "falls", "drowning", "nuclear", "stampede" ]
      )
    , ( "Violence"
      , [ "violence", "suicide", "war", "terrorism", "execution", "femicide", "police" ]
      )
    , ( "Work"
      , [ "occupation" ]
      )
    , ( "Future"
      , [ "future" ]
      )
    ]




{-| Collapse the many spellings of the United States into a single token "usa"
so that searching "USA", "US", "U.S.", or "United States" all match each other.
Bare "us" is only rewritten when it stands alone as a word, so substrings like
the "us" in "Australia" are left untouched. Operates on lowercased text.
-}
canonicalizeUsa : String -> String
canonicalizeUsa s =
    s
        |> String.replace "united states of america" " usa "
        |> String.replace "united states" " usa "
        |> String.words
        |> List.map
            (\w ->
                -- strip punctuation so "(US)", "US.", "U.S.", "U.S.A." all match
                case String.filter Char.isAlphaNum w of
                    "us" ->
                        "usa"

                    "usa" ->
                        "usa"

                    _ ->
                        w
            )
        |> String.join " "


applyFilters : Model -> List Risk -> List Risk
applyFilters m risks =
    let
        clauses =
            -- "suicide turkey, guyana suicide" → [["suicide","turkey"], ["guyana","suicide"]]
            m.query
                |> String.toLower
                |> String.split ","
                |> List.map (canonicalizeUsa >> String.words >> List.filter (not << String.isEmpty))
                |> List.filter (not << List.isEmpty)

        matchesQuery r =
            if List.isEmpty clauses then
                True

            else
                let
                    hay =
                        canonicalizeUsa
                            (String.toLower
                                (String.join " "
                                    [ r.name
                                    , r.category
                                    , r.exposure
                                    , Maybe.withDefault "" r.exposureDetail
                                    , Maybe.withDefault "" r.population
                                    , Maybe.withDefault "" r.region
                                    , Maybe.withDefault "" r.notes
                                    , Maybe.withDefault "" r.source.name
                                    , String.join " " r.tags
                                    ]
                                )
                            )

                    -- bare words of the haystack (punctuation stripped), so the
                    -- "usa" token can match whole-word instead of as a substring
                    hayWords =
                        hay
                            |> String.words
                            |> List.map (String.filter Char.isAlphaNum)
                            |> Set.fromList

                    tokenMatches t =
                        if t == "usa" then
                            -- whole-word: "us"/"usa"/"united states" match the
                            -- USA, but not the "us" inside e.g. "Australia"
                            Set.member "usa" hayWords

                        else
                            String.contains t hay

                    clauseMatches tokens =
                        List.all tokenMatches tokens
                in
                List.any clauseMatches clauses

        matchesCategory r =
            Set.isEmpty m.categoryFilter || Set.member r.category m.categoryFilter

        matchesExposure r =
            Set.isEmpty m.exposureFilter || Set.member r.exposure m.exposureFilter
    in
    risks
        |> List.filter (\r -> matchesQuery r && matchesCategory r && matchesExposure r)



-- CHART ----------------------------------------------------------------------


{-| Match the SVG's viewBox width to the actual rendered pixel width on
mobile so 1 SVG unit ≈ 1 screen pixel; otherwise text scales down with the
viewport and becomes unreadable. Desktop keeps a fixed 900-unit canvas.
-}
chartWidthFor : Int -> Float
chartWidthFor w =
    if w > 0 && w < 800 then
        toFloat (max 320 w)

    else
        900


padLeftFor : Int -> Float
padLeftFor w =
    if w > 0 && w < 800 then
        116

    else
        146


padRight : Float
padRight =
    24


padTop : Float
padTop =
    34


padBottom : Float
padBottom =
    50


{-| Minimum row height. Rows grow when their dots need more lanes.
-}
rowMin : Float
rowMin =
    26


labelHeight : Float
labelHeight =
    14


type alias Axis =
    { scale : Scale
    , maxVal : Float
    , minVal : Float
    , ticks : List Float
    , chartWidth : Float
    , padLeft : Float
    , gutter : Float
    , dotR : Float
    , maxLanes : Int
    , labelEvery : Int
    , compact : Bool
    }


laneGap : Axis -> Float
laneGap axis =
    axis.dotR * 1.8


buildAxis : Scale -> Int -> List Risk -> Axis
buildAxis scale windowWidth risks =
    let
        values =
            List.map .micromorts risks

        positives =
            List.filter (\v -> v > 0) values

        rawMax =
            List.maximum positives |> Maybe.withDefault 1

        rawMin =
            List.minimum positives |> Maybe.withDefault 1

        hasZero =
            List.any (\v -> v <= 0) values

        cw =
            chartWidthFor windowWidth

        pl =
            padLeftFor windowWidth

        mobile =
            windowWidth > 0 && windowWidth < 800

        dotR =
            if mobile then
                4.5

            else
                4

        maxLanes =
            if mobile then
                5

            else
                7
    in
    case scale of
        Linear ->
            let
                upper =
                    niceCeiling rawMax
            in
            { scale = scale
            , maxVal = upper
            , minVal = 0
            , ticks = linearTicks 0 upper 6
            , chartWidth = cw
            , padLeft = pl
            , gutter = 0
            , dotR = dotR
            , maxLanes = maxLanes
            , labelEvery = 1
            , compact = mobile
            }

        Log ->
            let
                maxExp =
                    toFloat (ceiling (logBase 10 rawMax))

                minExp =
                    toFloat (floor (logBase 10 rawMin))

                lo =
                    min minExp (maxExp - 1)

                hi =
                    max maxExp (lo + 1)

                -- Zero can't sit on a log axis; it gets a small gutter of its
                -- own instead of stretching the domain down to 10^-9.
                gutter =
                    if hasZero then
                        38

                    else
                        0

                perTick =
                    (cw - pl - padRight - gutter) / (hi - lo)
            in
            { scale = scale
            , maxVal = 10 ^ hi
            , minVal = 10 ^ lo
            , ticks = List.map (\e -> 10 ^ toFloat e) (List.range (round lo) (round hi))
            , chartWidth = cw
            , padLeft = pl
            , gutter = gutter
            , dotR = dotR
            , maxLanes = maxLanes
            , labelEvery =
                if perTick < 34 then
                    2

                else
                    1
            , compact = mobile
            }


niceCeiling : Float -> Float
niceCeiling x =
    if x <= 0 then
        1

    else
        let
            e =
                toFloat (floor (logBase 10 x))

            f =
                x / (10 ^ e)

            niceF =
                if f <= 1 then
                    1

                else if f <= 2 then
                    2

                else if f <= 2.5 then
                    2.5

                else if f <= 5 then
                    5

                else
                    10
        in
        niceF * (10 ^ e)


linearTicks : Float -> Float -> Int -> List Float
linearTicks lo hi target =
    let
        step =
            niceStep ((hi - lo) / toFloat target)

        first =
            toFloat (ceiling (lo / step)) * step

        go acc v =
            if v > hi + step / 2 then
                List.reverse acc

            else
                go (v :: acc) (v + step)
    in
    go [] first


niceStep : Float -> Float
niceStep raw =
    if raw <= 0 then
        1

    else
        let
            e =
                toFloat (floor (logBase 10 raw))

            f =
                raw / (10 ^ e)

            niceF =
                if f < 1.5 then
                    1

                else if f < 3 then
                    2

                else if f < 7 then
                    5

                else
                    10
        in
        niceF * (10 ^ e)


xForMicromorts : Axis -> Float -> Float
xForMicromorts axis mm =
    let
        usable =
            axis.chartWidth - axis.padLeft - padRight - axis.gutter

        x0 =
            axis.padLeft + axis.gutter
    in
    case axis.scale of
        Linear ->
            let
                f =
                    if axis.maxVal == 0 then
                        0

                    else
                        clamp 0 axis.maxVal mm / axis.maxVal
            in
            x0 + f * usable

        Log ->
            if mm <= 0 then
                axis.padLeft + 8

            else
                let
                    lo =
                        logBase 10 axis.minVal

                    hi =
                        logBase 10 axis.maxVal

                    f =
                        if hi == lo then
                            0

                        else
                            (clamp lo hi (logBase 10 mm) - lo) / (hi - lo)
                in
                x0 + f * usable


{-| One row in the chart — either a clickable group-header band or a
category row with its dots.
-}
type ChartRow
    = GroupHeader String Bool (List Risk) -- name, collapsed?, risks (populated only when collapsed)
    | CategoryRow String (List Risk)


{-| A dot with its x position and the lane it was pushed into. Lane 0 is the
row's center line; ±1, ±2… stack above and below it.
-}
type alias Placed =
    { risk : Risk
    , cx : Float
    , lane : Int
    }


type alias DotLabel =
    { cx : Float
    , label : String
    , width : Float
    , above : Bool
    }


type alias RowLayout =
    { row : ChartRow
    , placed : List Placed
    , labels : List DotLabel
    , top : Float
    , center : Float
    , height : Float
    , half : Float
    }


laneOffset : Int -> Int
laneOffset i =
    if i == 0 then
        0

    else if modBy 2 i == 1 then
        negate ((i + 1) // 2)

    else
        i // 2


{-| Beeswarm: walk the dots left to right and drop each into the first lane
where it doesn't collide with that lane's previous dot. When every lane is
taken the dot goes where there is the most room, so only the very densest
clusters overlap.
-}
placeDots : Axis -> List Risk -> List Placed
placeDots axis rs =
    let
        minDist =
            axis.dotR * 2 - 0.5

        lanes =
            List.range 0 (axis.maxLanes - 1)

        lastIn lastX i =
            Dict.get i lastX |> Maybe.withDefault (-1000)

        step ( cx, r ) ( lastX, acc ) =
            let
                free =
                    lanes
                        |> List.filter (\i -> lastIn lastX i + minDist <= cx)
                        |> List.head

                lane =
                    case free of
                        Just i ->
                            i

                        Nothing ->
                            lanes
                                |> List.sortBy (lastIn lastX)
                                |> List.head
                                |> Maybe.withDefault 0
            in
            ( Dict.insert lane cx lastX
            , { risk = r, cx = cx, lane = laneOffset lane } :: acc
            )
    in
    rs
        |> List.map (\r -> ( xForMicromorts axis r.micromorts, r ))
        |> List.sortBy Tuple.first
        |> List.foldl step ( Dict.empty, [] )
        |> Tuple.second
        |> List.reverse


{-| Name tags for selected dots. Tags go below the row; one that would run
into its left neighbor flips above instead.
-}
placeLabels : Model -> Axis -> List Placed -> List DotLabel
placeLabels model axis placed =
    let
        step p ( belowRight, aboveRight, acc ) =
            let
                label =
                    truncateLabel 26 p.risk.name

                w =
                    toFloat (String.length label) * 5.6 + 10

                x =
                    clamp (axis.padLeft + w / 2) (axis.chartWidth - 4 - w / 2) p.cx

                left =
                    x - w / 2
            in
            if left >= belowRight + 3 || left < aboveRight + 3 then
                ( x + w / 2, aboveRight, { cx = x, label = label, width = w, above = False } :: acc )

            else
                ( belowRight, x + w / 2, { cx = x, label = label, width = w, above = True } :: acc )

        third ( _, _, c ) =
            c
    in
    placed
        |> List.filter (\p -> Set.member p.risk.slug model.selected)
        |> List.foldl step ( -1000, -1000, [] )
        |> third
        |> List.reverse


layoutRows : Model -> Axis -> List ChartRow -> ( List RowLayout, Float )
layoutRows model axis rows =
    let
        multi =
            Set.size model.selected > 1

        step row ( y, acc ) =
            let
                rs =
                    case row of
                        GroupHeader _ True groupRisks ->
                            groupRisks

                        GroupHeader _ False _ ->
                            []

                        CategoryRow _ catRisks ->
                            catRisks

                placed =
                    placeDots axis rs

                maxLane =
                    placed
                        |> List.map (\p -> abs p.lane)
                        |> List.maximum
                        |> Maybe.withDefault 0

                half =
                    toFloat maxLane * laneGap axis + axis.dotR

                labels =
                    if multi then
                        placeLabels model axis placed

                    else
                        []

                topPad =
                    if List.any .above labels then
                        labelHeight + 2

                    else
                        0

                bottomPad =
                    if List.any (\l -> not l.above) labels then
                        labelHeight + 2

                    else
                        0

                body =
                    max rowMin (2 * half + 10)

                height =
                    topPad + body + bottomPad
            in
            ( y + height
            , { row = row
              , placed = placed
              , labels = labels
              , top = y
              , center = y + topPad + body / 2
              , height = height
              , half = half
              }
                :: acc
            )

        ( bottom, reversed ) =
            List.foldl step ( padTop, [] ) rows
    in
    ( List.reverse reversed, bottom - padTop )


{-| The "one ordinary day alive" baseline, used as a reference line on the
chart and as the yardstick in the detail panel.
-}
referenceRisk : List Risk -> Maybe Risk
referenceRisk rs =
    defaultSelection rs |> Maybe.andThen (\slug -> findBy slug rs)


chart : Model -> List Risk -> List Risk -> Html Msg
chart model allRisks risks =
    let
        axis =
            buildAxis model.scale model.windowWidth risks

        ( layouts, bodyHeight ) =
            layoutRows model axis (buildChartRows model risks)

        chartHeight =
            padTop + padBottom + max 60 bodyHeight

        emptyNote =
            if List.isEmpty risks then
                [ text_
                    [ SA.x (String.fromFloat ((axis.padLeft + axis.chartWidth - padRight) / 2))
                    , SA.y (String.fromFloat (padTop + 34))
                    , SA.class "empty-note"
                    , SA.textAnchor "middle"
                    ]
                    [ Svg.text "No risks match these filters." ]
                ]

            else
                []
    in
    div [ class "chart-wrap" ]
        [ svg
            [ SA.viewBox ("0 0 " ++ String.fromFloat axis.chartWidth ++ " " ++ String.fromFloat chartHeight)
            , SA.class "chart"
            ]
            (xAxis axis chartHeight (referenceRisk allRisks)
                :: List.concatMap (renderRow model axis) layouts
                ++ emptyNote
                ++ [ hoverTip model axis layouts ]
            )
        ]


buildChartRows : Model -> List Risk -> List ChartRow
buildChartRows model risks =
    let
        presentCats =
            Set.fromList (List.map .category risks)

        groupedHere =
            List.concatMap Tuple.second categoryGroups
                |> Set.fromList

        sectionsFromGroups =
            List.filterMap
                (\( groupName, cats ) ->
                    let
                        present =
                            List.filter (\c -> Set.member c presentCats) cats
                    in
                    case present of
                        [] ->
                            Nothing

                        _ ->
                            Just ( groupName, present )
                )
                categoryGroups

        leftover =
            presentCats
                |> Set.toList
                |> List.filter (\c -> not (Set.member c groupedHere))
                |> List.sort

        allSections =
            if List.isEmpty leftover then
                sectionsFromGroups

            else
                sectionsFromGroups ++ [ ( "Other", leftover ) ]

        toRows ( groupName, cats ) =
            let
                catSet =
                    Set.fromList cats

                groupRisks =
                    List.filter (\r -> Set.member r.category catSet) risks

                catRows =
                    List.map (\c -> CategoryRow c (List.filter (\r -> r.category == c) risks)) cats

                collapsed =
                    Set.member groupName model.collapsedGroups
            in
            if collapsed then
                [ GroupHeader groupName True groupRisks ]

            else
                GroupHeader groupName False [] :: catRows
    in
    List.concatMap toRows allSections


renderRow : Model -> Axis -> RowLayout -> List (Svg Msg)
renderRow model axis l =
    let
        dots =
            renderDots model axis l

        labels =
            List.map (dotLabel l) l.labels
    in
    case l.row of
        GroupHeader name collapsed _ ->
            groupHeader axis name collapsed l :: dots :: labels

        CategoryRow cat _ ->
            categoryLabel axis cat l ++ (dots :: labels)


groupHeader : Axis -> String -> Bool -> RowLayout -> Svg Msg
groupHeader axis name collapsed l =
    let
        arrow =
            if collapsed then
                "▸"

            else
                "▾"

        state =
            if collapsed then
                " collapsed"

            else
                ""
    in
    g
        [ SA.class ("group-header " ++ groupClass name ++ state)
        , SE.onClick (ToggleGroup name)
        ]
        [ rect
            [ SA.x "0"
            , SA.y (String.fromFloat l.top)
            , SA.width (String.fromFloat axis.chartWidth)
            , SA.height (String.fromFloat l.height)
            , SA.class ("group-header-bg" ++ state)
            ]
            []
        , line
            [ SA.x1 "0"
            , SA.x2 (String.fromFloat axis.chartWidth)
            , SA.y1 (String.fromFloat l.top)
            , SA.y2 (String.fromFloat l.top)
            , SA.class "group-sep"
            ]
            []
        , text_
            [ SA.x (String.fromFloat (axis.padLeft - 10))
            , SA.y (String.fromFloat (l.center + 4))
            , SA.class "group-header-label"
            , SA.textAnchor "end"
            ]
            [ Svg.text (name ++ " ")
            , tspan [ SA.class "chevron" ] [ Svg.text arrow ]
            ]
        ]


categoryLabel : Axis -> String -> RowLayout -> List (Svg Msg)
categoryLabel axis cat l =
    let
        displayCat =
            if String.startsWith "baseline " cat then
                String.dropLeft 9 cat

            else
                cat
    in
    if axis.compact then
        [ text_
            [ SA.x (String.fromFloat (axis.padLeft - 10))
            , SA.y (String.fromFloat (l.center + 4))
            , SA.class "row-label"
            , SA.textAnchor "end"
            ]
            [ Svg.text displayCat ]
        ]

    else
        [ text_
            [ SA.x (String.fromFloat (axis.padLeft - 24))
            , SA.y (String.fromFloat (l.center + 4))
            , SA.class "row-label"
            , SA.textAnchor "end"
            ]
            [ Svg.text displayCat ]
        , circle
            [ SA.cx (String.fromFloat (axis.padLeft - 14))
            , SA.cy (String.fromFloat l.center)
            , SA.r "3.5"
            , SA.class ("dot swatch " ++ catClass cat)
            ]
            []
        ]


{-| Keyed so that pulling selected dots to the front moves DOM nodes rather
than re-patching the one under the cursor (which would make hover flicker).
-}
renderDots : Model -> Axis -> RowLayout -> Svg Msg
renderDots model axis l =
    let
        isSel p =
            Set.member p.risk.slug model.selected

        ordered =
            List.filter (not << isSel) l.placed ++ List.filter isSel l.placed
    in
    Svg.Keyed.node "g"
        []
        (List.map (\p -> ( p.risk.slug, dot model axis l.center p )) ordered)


{-| Read modifier keys off the click event so Cmd/Ctrl toggles a dot and
Shift selects a range, mirroring native list multi-select.
-}
clickDecoder : String -> Decoder Msg
clickDecoder slug =
    D.map3
        (\meta ctrl shift ->
            SelectClick slug
                (if shift then
                    Range

                 else if meta || ctrl then
                    Toggle

                 else
                    Plain
                )
        )
        (D.field "metaKey" D.bool)
        (D.field "ctrlKey" D.bool)
        (D.field "shiftKey" D.bool)


dot : Model -> Axis -> Float -> Placed -> Svg Msg
dot model axis center p =
    let
        r =
            p.risk

        isHovered =
            model.hovered == Just r.slug

        isSelected =
            Set.member r.slug model.selected
    in
    circle
        [ SA.cx (String.fromFloat p.cx)
        , SA.cy (String.fromFloat (center + toFloat p.lane * laneGap axis))
        , SA.r
            (String.fromFloat
                (if isHovered || isSelected then
                    axis.dotR + 2.5

                 else
                    axis.dotR
                )
            )
        , SA.class
            ("dot "
                ++ catClass r.category
                ++ (if isSelected then
                        " selected"

                    else
                        ""
                   )
            )
        , SE.onMouseOver (Hover (Just r.slug))
        , SE.onMouseOut (Hover Nothing)
        , SE.on "click" (clickDecoder r.slug)
        ]
        []


{-| Name tag for a selected dot, sitting just outside the row's swarm.
-}
dotLabel : RowLayout -> DotLabel -> Svg Msg
dotLabel l d =
    let
        topY =
            if d.above then
                l.center - l.half - 3 - labelHeight

            else
                l.center + l.half + 3
    in
    g [ SA.class "dot-label" ]
        [ rect
            [ SA.x (String.fromFloat (d.cx - d.width / 2))
            , SA.y (String.fromFloat topY)
            , SA.width (String.fromFloat d.width)
            , SA.height (String.fromFloat labelHeight)
            , SA.rx "3"
            , SA.class "dot-label-bg"
            ]
            []
        , text_
            [ SA.x (String.fromFloat d.cx)
            , SA.y (String.fromFloat (topY + 10.5))
            , SA.textAnchor "middle"
            , SA.class "dot-label-text"
            ]
            [ Svg.text d.label ]
        ]


{-| Tooltip next to the hovered dot: name and value right where the eye is.
-}
hoverTip : Model -> Axis -> List RowLayout -> Svg Msg
hoverTip model axis layouts =
    let
        find slug =
            layouts
                |> List.concatMap
                    (\l ->
                        l.placed
                            |> List.filter (\p -> p.risk.slug == slug)
                            |> List.map (\p -> ( l, p ))
                    )
                |> List.head
    in
    case Maybe.andThen find model.hovered of
        Nothing ->
            Svg.text ""

        Just ( l, p ) ->
            let
                name =
                    truncateLabel 44 p.risk.name

                value =
                    formatMicromorts p.risk.micromorts ++ " µmt " ++ humanizeExposure p.risk.exposure

                w =
                    toFloat (String.length name + String.length value + 2) * 6.3 + 18

                h =
                    22

                cy =
                    l.center + toFloat p.lane * laneGap axis

                x =
                    clamp (4 + w / 2) (axis.chartWidth - 4 - w / 2) p.cx

                above =
                    cy - axis.dotR - 8 - h

                topY =
                    if above < 2 then
                        cy + axis.dotR + 8

                    else
                        above
            in
            g [ SA.class "hover-tip" ]
                [ rect
                    [ SA.x (String.fromFloat (x - w / 2))
                    , SA.y (String.fromFloat topY)
                    , SA.width (String.fromFloat w)
                    , SA.height (String.fromFloat h)
                    , SA.rx "5"
                    ]
                    []
                , text_
                    [ SA.x (String.fromFloat (x - w / 2 + 9))
                    , SA.y (String.fromFloat (topY + 15))
                    ]
                    [ tspan [ SA.class "tip-name" ] [ Svg.text name ]
                    , tspan [ SA.class "tip-value", SA.dx "10" ] [ Svg.text value ]
                    ]
                ]


truncateLabel : Int -> String -> String
truncateLabel n s =
    if String.length s <= n then
        s

    else
        String.trimRight (String.left (n - 1) s) ++ "…"


xAxis : Axis -> Float -> Maybe Risk -> Svg msg
xAxis axis chartHeight ref =
    let
        axisY =
            chartHeight - padBottom + 6

        plotLeft =
            axis.padLeft

        plotRight =
            axis.chartWidth - padRight

        title =
            case axis.scale of
                Linear ->
                    "micromorts, linear scale"

                Log ->
                    "micromorts, log scale: each step is 10× riskier"

        zeroTick =
            if axis.gutter > 0 then
                [ text_
                    [ SA.x (String.fromFloat (axis.padLeft + 8))
                    , SA.y (String.fromFloat (axisY + 16))
                    , SA.class "axis-label"
                    , SA.textAnchor "middle"
                    ]
                    [ Svg.text "0" ]
                ]

            else
                []

        refMark =
            case ref of
                Just r ->
                    if r.micromorts >= axis.minVal && r.micromorts <= axis.maxVal then
                        let
                            x =
                                xForMicromorts axis r.micromorts

                            anchor =
                                if x < plotLeft + 90 then
                                    "start"

                                else if x > plotRight - 90 then
                                    "end"

                                else
                                    "middle"
                        in
                        [ line
                            [ SA.x1 (String.fromFloat x)
                            , SA.x2 (String.fromFloat x)
                            , SA.y1 (String.fromFloat (padTop - 10))
                            , SA.y2 (String.fromFloat axisY)
                            , SA.class "ref-line"
                            ]
                            []
                        , text_
                            [ SA.x (String.fromFloat x)
                            , SA.y "16"
                            , SA.class "ref-label"
                            , SA.textAnchor anchor
                            ]
                            [ Svg.text ("an ordinary day alive ≈ " ++ formatMicromorts r.micromorts ++ " µmt") ]
                        ]

                    else
                        []

                Nothing ->
                    []
    in
    g [ SA.class "axis" ]
        (List.concatMap (tickGroup axis axisY) axis.ticks
            ++ zeroTick
            ++ [ line
                    [ SA.x1 (String.fromFloat plotLeft)
                    , SA.x2 (String.fromFloat plotRight)
                    , SA.y1 (String.fromFloat axisY)
                    , SA.y2 (String.fromFloat axisY)
                    , SA.class "axis-line"
                    ]
                    []
               , text_
                    [ SA.x (String.fromFloat ((plotLeft + plotRight) / 2))
                    , SA.y (String.fromFloat (axisY + 36))
                    , SA.class "axis-title"
                    , SA.textAnchor "middle"
                    ]
                    [ Svg.text title ]
               ]
            ++ refMark
        )


tickGroup : Axis -> Float -> Float -> List (Svg msg)
tickGroup axis axisY value =
    let
        x =
            xForMicromorts axis value

        ( label, labeled ) =
            case axis.scale of
                Log ->
                    let
                        e =
                            round (logBase 10 value)
                    in
                    ( formatLogTick e, modBy axis.labelEvery e == 0 )

                Linear ->
                    ( formatTickValue value, True )

        grid =
            line
                [ SA.x1 (String.fromFloat x)
                , SA.x2 (String.fromFloat x)
                , SA.y1 (String.fromFloat (padTop - 4))
                , SA.y2 (String.fromFloat axisY)
                , SA.class "grid-line"
                ]
                []
    in
    if labeled then
        [ grid
        , text_
            [ SA.x (String.fromFloat x)
            , SA.y (String.fromFloat (axisY + 16))
            , SA.class "axis-label"
            , SA.textAnchor "middle"
            ]
            [ Svg.text label ]
        ]

    else
        [ grid ]


{-| Plain numbers instead of 10ⁿ: 0.001, 1, 10k, 1M.
-}
formatLogTick : Int -> String
formatLogTick e =
    if e >= 6 then
        String.fromInt (10 ^ (e - 6)) ++ "M"

    else if e >= 3 then
        String.fromInt (10 ^ (e - 3)) ++ "k"

    else if e >= 0 then
        String.fromInt (10 ^ e)

    else
        "0." ++ String.repeat (negate e - 1) "0" ++ "1"


formatTickValue : Float -> String
formatTickValue v =
    if v >= 1000 then
        let
            k =
                v / 1000
        in
        if k >= 100 then
            formatInt (round k) ++ "k"

        else if k == toFloat (round k) then
            String.fromInt (round k) ++ "k"

        else
            toFixed 1 k ++ "k"

    else if v >= 1 then
        if v == toFloat (round v) then
            String.fromInt (round v)

        else
            toFixed 1 v

    else
        toFixed 2 v



-- DETAIL ---------------------------------------------------------------------


{-| Hovering a dot always previews that single risk; otherwise the panel
shows the current selection — one full card, or a compact comparison list
when several dots are selected.
-}
detailPanel : Model -> List Risk -> Html Msg
detailPanel model risks =
    let
        perDay =
            referenceRisk risks |> Maybe.map .micromorts
    in
    case Maybe.andThen (\h -> findBy h risks) model.hovered of
        Just r ->
            singleDetail perDay r

        Nothing ->
            selectionDetail perDay model risks


selectionDetail : Maybe Float -> Model -> List Risk -> Html Msg
selectionDetail perDay model risks =
    let
        selRisks =
            risks
                |> List.filter (\r -> Set.member r.slug model.selected)
                |> List.sortBy (\r -> negate r.micromorts)
    in
    case selRisks of
        [] ->
            div [ class "detail empty" ]
                [ p [] [ text "Hover or click a dot to see details." ]
                , p [ class "muted small" ]
                    [ text "Cmd/Ctrl-click to add a dot, Shift-click to select a range." ]
                ]

        [ r ] ->
            singleDetail perDay r

        many ->
            comparisonDetail many


singleDetail : Maybe Float -> Risk -> Html Msg
singleDetail perDay r =
    let
        context =
            List.filterMap identity
                [ r.region
                , Maybe.map String.fromInt r.year
                ]

        fact title m =
            case m of
                Just s ->
                    [ Html.dt [] [ text title ], Html.dd [] [ text s ] ]

                Nothing ->
                    []

        equiv title m =
            case m of
                Just s ->
                    div [ class "equiv-row" ]
                        [ span [ class "k" ] [ text title ], span [] [ text s ] ]

                Nothing ->
                    text ""
    in
    div [ class "detail" ]
        [ p [ class "eyebrow" ]
            [ span [ class ("badge " ++ catClass r.category) ] [ text r.category ]
            , span [ class "muted" ] [ text (String.join " · " context) ]
            ]
        , h2 [] [ text r.name ]
        , p [ class "headline" ]
            [ span [ class "big" ] [ text (formatMicromorts r.micromorts) ]
            , span [ class "unit" ] [ text " µmt " ]
            , span [ class "muted" ] [ text (humanizeExposure r.exposure) ]
            ]
        , div [ class "equiv" ]
            [ equiv "Odds" (oddsText r.micromorts)
            , equiv "Same as" (Maybe.andThen (\d -> lifeEquivalent d r.micromorts) perDay)
            ]
        , Html.dl [ class "facts" ]
            (List.concat
                [ fact "What" r.exposureDetail
                , fact "Who" r.population
                , fact "Original" r.originalValue
                , fact "Notes" r.notes
                ]
            )
        , viewTags r.tags
        , viewSource r.source
        ]


oddsText : Float -> Maybe String
oddsText mm =
    if mm <= 0 then
        Nothing

    else if mm >= 10000 then
        Just (trimZeros (toFixed 1 (mm / 10000)) ++ "% chance of dying")

    else
        Just ("1 in " ++ formatInt (round (1000000 / mm)) ++ " chance of dying")


{-| Express a risk as the stretch of ordinary life that carries the same
chance of death: the whole point of the micromort as a unit.
-}
lifeEquivalent : Float -> Float -> Maybe String
lifeEquivalent perDay mm =
    if mm <= 0 || perDay <= 0 then
        Nothing

    else
        let
            days =
                mm / perDay

            amount n unit =
                let
                    s =
                        if n >= 100 then
                            formatInt (round n)

                        else if n >= 10 then
                            trimZeros (toFixed 1 n)

                        else
                            trimZeros (toFixed 2 n)
                in
                s
                    ++ " "
                    ++ unit
                    ++ (if s == "1" then
                            ""

                        else
                            "s"
                       )

            span_ =
                if days >= 365 then
                    amount (days / 365) "year"

                else if days >= 1 then
                    amount days "day"

                else if days * 24 >= 1 then
                    amount (days * 24) "hour"

                else if days * 1440 >= 1 then
                    amount (days * 1440) "minute"

                else if days * 86400 >= 1 then
                    amount (days * 86400) "second"

                else
                    "less than a second"
        in
        Just (span_ ++ " of ordinary life")


comparisonDetail : List Risk -> Html Msg
comparisonDetail rs =
    let
        lo =
            rs
                |> List.map .micromorts
                |> List.filter (\v -> v > 0)
                |> List.minimum
                |> Maybe.withDefault 1

        exposures =
            uniqueSorted (List.map .exposure rs)
    in
    div [ class "detail comparison" ]
        [ div [ class "comparison-head" ]
            [ h2 [] [ text (String.fromInt (List.length rs) ++ " selected") ]
            , button [ class "clear", onClick ClearSelection ] [ text "Clear" ]
            ]
        , p [ class "muted small" ] [ text "Riskiest first. × is the multiple of the lowest." ]
        , if List.length exposures > 1 then
            p [ class "caution small" ]
                [ text
                    ("Mixed exposures ("
                        ++ String.join ", " (List.map humanizeExposure exposures)
                        ++ "): not like for like."
                    )
                ]

          else
            text ""
        , div [ class "comparison-list" ] (List.map (comparisonRow lo) rs)
        ]


comparisonRow : Float -> Risk -> Html Msg
comparisonRow lo r =
    let
        ratio =
            r.micromorts / lo

        mult =
            if ratio >= 100 then
                formatInt (round ratio)

            else if ratio >= 10 then
                trimZeros (toFixed 0 ratio)

            else
                trimZeros (toFixed 1 ratio)
    in
    div [ class "comparison-row" ]
        [ span [ class ("badge swatch-dot " ++ catClass r.category), A.title r.category ] []
        , span [ class "cmp-name", A.title r.name ] [ text r.name ]
        , span [ class "cmp-val" ] [ text (formatMicromorts r.micromorts ++ " µmt") ]
        , span [ class "cmp-mult" ] [ text (mult ++ "×") ]
        , button
            [ class "cmp-remove"
            , A.title "Remove from selection"
            , onClick (Deselect r.slug)
            ]
            [ text "×" ]
        ]


maybeP : String -> Maybe String -> Html msg
maybeP prefix m =
    case m of
        Just s ->
            p [ class "muted small" ] [ text (prefix ++ s) ]

        Nothing ->
            text ""


viewTags : List String -> Html msg
viewTags ts =
    if List.isEmpty ts then
        text ""

    else
        p [ class "tags" ]
            (List.map (\t -> span [ class "tag" ] [ text t ]) ts)


viewSource : Source -> Html msg
viewSource s =
    case s.url of
        Just u ->
            p [ class "small" ]
                [ text "Source: "
                , a [ href u, target "_blank" ]
                    [ text (Maybe.withDefault u s.name) ]
                ]

        Nothing ->
            case s.name of
                Just n ->
                    p [ class "small" ] [ text ("Source: " ++ n) ]

                Nothing ->
                    text ""


findBy : String -> List Risk -> Maybe Risk
findBy slug =
    List.filter (\r -> r.slug == slug) >> List.head


-- HELPERS --------------------------------------------------------------------


uniqueSorted : List String -> List String
uniqueSorted xs =
    xs |> Set.fromList |> Set.toList


humanizeExposure : String -> String
humanizeExposure e =
    case e of
        "per_event" ->
            "per event"

        "per_year" ->
            "per year"

        "per_day" ->
            "per day"

        "per_hour" ->
            "per hour"

        "per_mile" ->
            "per mile"

        "per_km" ->
            "per km"

        "lifetime" ->
            "lifetime"

        _ ->
            String.replace "_" " " e


formatMicromorts : Float -> String
formatMicromorts m =
    if m >= 1000 then
        formatInt (round m)

    else if m >= 10 then
        trimZeros (toFixed 1 m)

    else if m >= 1 then
        trimZeros (toFixed 2 m)

    else if m >= 0.01 then
        trimZeros (toFixed 3 m)

    else
        trimZeros (toFixed 5 m)


trimZeros : String -> String
trimZeros s =
    if not (String.contains "." s) then
        s

    else if String.endsWith "0" s then
        trimZeros (String.dropRight 1 s)

    else if String.endsWith "." s then
        String.dropRight 1 s

    else
        s


toFixed : Int -> Float -> String
toFixed n x =
    let
        mult =
            toFloat (10 ^ n)

        rounded =
            toFloat (round (x * mult)) / mult

        s =
            String.fromFloat rounded
    in
    case String.split "." s of
        [ a ] ->
            if n == 0 then
                a

            else
                a ++ "." ++ String.repeat n "0"

        [ a, b ] ->
            if String.length b >= n then
                a ++ "." ++ String.left n b

            else
                a ++ "." ++ b ++ String.repeat (n - String.length b) "0"

        _ ->
            s


formatInt : Int -> String
formatInt n =
    let
        s =
            String.fromInt (abs n)

        grouped =
            s
                |> String.toList
                |> List.reverse
                |> List.indexedMap
                    (\i c ->
                        if i > 0 && modBy 3 i == 0 then
                            String.fromList [ c, ',' ]

                        else
                            String.fromChar c
                    )
                |> List.reverse
                |> String.concat
    in
    if n < 0 then
        "-" ++ grouped

    else
        grouped



-- MAIN -----------------------------------------------------------------------


main : Program Int Model Msg
main =
    Browser.application
        { init = init
        , update = update
        , subscriptions = \_ -> Browser.Events.onResize (\w _ -> WindowResized w)
        , view = \m -> { title = "Micromort risk visualizer", body = [ view m ] }
        , onUrlRequest = LinkClicked
        , onUrlChange = UrlChanged
        }
