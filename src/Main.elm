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
        if Dict.get "scale" pairs == Just "log" then
            Log

        else
            Linear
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
                , if m.scale == Log then
                    Just (UB.string "scale" "log")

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
    in
    div [ class "layout" ]
        [ div [ class "toolbar" ]
            [ div [ class "toolbar-row toolbar-row-top" ]
                [ input
                    [ type_ "search"
                    , placeholder "search name / tag / source…"
                    , value model.query
                    , onInput QueryChanged
                    , class "search"
                    ]
                    []
                ]
            , div [ class "toolbar-row toolbar-row-mid" ]
                [ scaleToggle model.scale
                , button [ class "clear", onClick ClearFilters ] [ text "Clear filters" ]
                , button [ class "share", onClick CopyLink ]
                    [ text
                        (if model.linkCopied then
                            "Copied!"

                         else
                            "Copy link"
                        )
                    ]
                ]
            , div [ class "toolbar-row toolbar-row-filters" ]
                [ inlineFilter "Exposure" model.exposureFilter ToggleExposure allExposures
                ]
            ]
        , div [ class "content" ]
            [ chart model filtered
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
        100

    else
        120


padRight : Float
padRight =
    20


padTop : Float
padTop =
    30


padBottom : Float
padBottom =
    40


rowHeight : Float
rowHeight =
    30


type alias Axis =
    { scale : Scale
    , maxVal : Float
    , minVal : Float
    , ticks : List Float
    , chartWidth : Float
    , padLeft : Float
    }


buildAxis : Scale -> Int -> List Risk -> Axis
buildAxis scale windowWidth risks =
    let
        values =
            List.map .micromorts risks

        rawMax =
            List.maximum values |> Maybe.withDefault 1

        rawMin =
            List.minimum values |> Maybe.withDefault 0

        safeMax =
            if rawMax <= 0 then
                1

            else
                rawMax

        cw =
            chartWidthFor windowWidth

        pl =
            padLeftFor windowWidth
    in
    case scale of
        Linear ->
            let
                upper =
                    niceCeiling safeMax

                ticks =
                    linearTicks 0 upper 6
            in
            { scale = scale, maxVal = upper, minVal = 0, ticks = ticks, chartWidth = cw, padLeft = pl }

        Log ->
            let
                maxExp =
                    toFloat (ceiling (logBase 10 (max 1.0e-9 safeMax)))

                minExp =
                    toFloat (floor (logBase 10 (max 1.0e-9 rawMin)))

                lo =
                    min (minExp) (maxExp - 1)

                hi =
                    max maxExp (lo + 1)
            in
            { scale = scale
            , maxVal = 10 ^ hi
            , minVal = 10 ^ lo
            , ticks = List.map (\e -> 10 ^ toFloat e) (List.range (round lo) (round hi))
            , chartWidth = cw
            , padLeft = pl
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
            axis.chartWidth - axis.padLeft - padRight
    in
    case axis.scale of
        Linear ->
            let
                clamped =
                    clamp 0 axis.maxVal mm

                f =
                    if axis.maxVal == 0 then
                        0

                    else
                        clamped / axis.maxVal
            in
            axis.padLeft + f * usable

        Log ->
            let
                e =
                    logBase 10 (max 1.0e-12 mm)

                lo =
                    logBase 10 axis.minVal

                hi =
                    logBase 10 axis.maxVal

                clamped =
                    clamp lo hi e

                f =
                    if hi == lo then
                        0

                    else
                        (clamped - lo) / (hi - lo)
            in
            axis.padLeft + f * usable


{-| One row in the chart — either a clickable group-header band or a
category row with its dots.
-}
type ChartRow
    = GroupHeader String Bool (List Risk) -- name, collapsed?, risks (populated only when collapsed)
    | CategoryRow String (List Risk)


chart : Model -> List Risk -> Svg Msg
chart model risks =
    let
        rows =
            buildChartRows model risks

        nRows =
            max 1 (List.length rows)

        chartHeight =
            padTop + padBottom + rowHeight * toFloat nRows

        axis =
            buildAxis model.scale model.windowWidth risks
    in
    div [ class "chart-wrap" ]
        [ svg
            [ SA.viewBox ("0 0 " ++ String.fromFloat axis.chartWidth ++ " " ++ String.fromFloat chartHeight)
            , SA.class "chart"
            ]
            (xAxis axis chartHeight :: renderChartRows model axis rows)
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


renderChartRows : Model -> Axis -> List ChartRow -> List (Svg Msg)
renderChartRows model axis rows =
    List.concat
        (List.indexedMap
            (\i r ->
                let
                    y =
                        padTop + (toFloat i + 0.5) * rowHeight
                in
                case r of
                    GroupHeader name collapsed groupRisks ->
                        renderGroupHeader model axis name collapsed groupRisks y

                    CategoryRow cat rs ->
                        renderCategoryRow model axis cat rs y
            )
            rows
        )


renderGroupHeader : Model -> Axis -> String -> Bool -> List Risk -> Float -> List (Svg Msg)
renderGroupHeader model axis name collapsed groupRisks y =
    let
        arrow =
            if collapsed then
                "▸"

            else
                "▾"

        labelText =
            name ++ " "

        -- Label as a single right-aligned text element with the chevron as
        -- the last character. textAnchor "end" anchors the rightmost glyph
        -- (the chevron) to padLeft - 10 so chevrons line up vertically
        -- across all groups regardless of label length.
        labelEl =
            text_
                [ SA.x (String.fromFloat (axis.padLeft - 10))
                , SA.y (String.fromFloat (y + 4))
                , SA.class "group-header-label"
                , SA.textAnchor "end"
                ]
                [ Svg.text labelText
                , tspan [ SA.class "chevron" ] [ Svg.text arrow ]
                ]
    in
    if collapsed then
        g
            [ SA.class ("group-header collapsed " ++ groupClass name)
            , SE.onClick (ToggleGroup name)
            ]
            [ rect
                [ SA.x "0"
                , SA.y (String.fromFloat (y - rowHeight / 2 + 1))
                , SA.width (String.fromFloat axis.chartWidth)
                , SA.height (String.fromFloat (rowHeight - 2))
                , SA.class "group-header-bg collapsed"
                ]
                []
            , labelEl
            ]
            :: List.map (dot model axis y) groupRisks

    else
        [ g
            [ SA.class ("group-header " ++ groupClass name)
            , SE.onClick (ToggleGroup name)
            ]
            [ rect
                [ SA.x "0"
                , SA.y (String.fromFloat (y - rowHeight / 2 + 1))
                , SA.width (String.fromFloat axis.chartWidth)
                , SA.height (String.fromFloat (rowHeight - 2))
                , SA.class "group-header-bg"
                ]
                []
            , labelEl
            ]
        ]


renderCategoryRow : Model -> Axis -> String -> List Risk -> Float -> List (Svg Msg)
renderCategoryRow model axis cat rs y =
    let
        displayCat =
            if String.startsWith "baseline " cat then
                String.dropLeft 9 cat

            else
                cat
    in
    text_
        [ SA.x (String.fromFloat (axis.padLeft - 10))
        , SA.y (String.fromFloat (y + 4))
        , SA.class ("row-label " ++ catClass cat)
        , SA.textAnchor "end"
        ]
        [ Svg.text displayCat ]
        :: List.map (dot model axis y) rs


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


dot : Model -> Axis -> Float -> Risk -> Svg Msg
dot model axis y r =
    let
        cx =
            xForMicromorts axis r.micromorts

        isHovered =
            model.hovered == Just r.slug

        isSelected =
            Set.member r.slug model.selected

        circleEl =
            circle
                [ SA.cx (String.fromFloat cx)
                , SA.cy (String.fromFloat y)
                , SA.r
                    (if isHovered || isSelected then
                        "8"

                     else
                        "5"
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
                [ Svg.title [] [ Svg.text (r.name ++ "  —  " ++ formatMicromorts r.micromorts ++ " µmt " ++ humanizeExposure r.exposure) ] ]
    in
    -- When several dots are selected, tag each with a small label so the
    -- chart is readable on its own. A single selection needs no tag — the
    -- detail panel already names it.
    if isSelected && Set.size model.selected > 1 then
        g [ SA.class "dot-label-group" ] [ circleEl, dotLabel cx y r.name ]

    else
        circleEl


{-| A compact, semi-transparent name tag rendered just below a selected dot.
The name is truncated and the backing pill is translucent so it identifies
the dot without hiding the dots underneath it.
-}
dotLabel : Float -> Float -> String -> Svg Msg
dotLabel cx y name =
    let
        label =
            truncateLabel 22 name

        width =
            toFloat (String.length label) * 5.6 + 8

        topY =
            y + 7
    in
    g [ SA.class "dot-label" ]
        [ rect
            [ SA.x (String.fromFloat (cx - width / 2))
            , SA.y (String.fromFloat topY)
            , SA.width (String.fromFloat width)
            , SA.height "13"
            , SA.rx "3"
            , SA.class "dot-label-bg"
            ]
            []
        , text_
            [ SA.x (String.fromFloat cx)
            , SA.y (String.fromFloat (topY + 10))
            , SA.textAnchor "middle"
            , SA.class "dot-label-text"
            ]
            [ Svg.text label ]
        ]


truncateLabel : Int -> String -> String
truncateLabel n s =
    if String.length s <= n then
        s

    else
        String.trimRight (String.left (n - 1) s) ++ "…"


xAxis : Axis -> Float -> Svg msg
xAxis axis chartHeight =
    let
        axisY =
            chartHeight - padBottom + 8

        scaleLabel =
            case axis.scale of
                Linear ->
                    "micromorts per exposure (linear)"

                Log ->
                    "micromorts per exposure (log scale)"
    in
    g [ SA.class "axis" ]
        (line
            [ SA.x1 (String.fromFloat axis.padLeft)
            , SA.x2 (String.fromFloat (axis.chartWidth - padRight))
            , SA.y1 (String.fromFloat axisY)
            , SA.y2 (String.fromFloat axisY)
            , SA.class "axis-line"
            ]
            []
            :: List.concatMap (tickGroup axis chartHeight) axis.ticks
            ++ [ text_
                    [ SA.x (String.fromFloat ((axis.padLeft + axis.chartWidth - padRight) / 2))
                    , SA.y "18"
                    , SA.class "axis-title"
                    , SA.textAnchor "middle"
                    ]
                    [ Svg.text scaleLabel ]
               ]
        )


tickGroup : Axis -> Float -> Float -> List (Svg msg)
tickGroup axis chartHeight value =
    let
        x =
            xForMicromorts axis value

        axisY =
            chartHeight - padBottom + 8

        label =
            case axis.scale of
                Log ->
                    let
                        e =
                            round (logBase 10 value)
                    in
                    "10" ++ superscript e

                Linear ->
                    formatTickValue value
    in
    [ line
        [ SA.x1 (String.fromFloat x)
        , SA.x2 (String.fromFloat x)
        , SA.y1 (String.fromFloat (axisY - 4))
        , SA.y2 (String.fromFloat (axisY + 4))
        , SA.class "axis-tick"
        ]
        []
    , text_
        [ SA.x (String.fromFloat x)
        , SA.y (String.fromFloat (axisY + 20))
        , SA.class "axis-label"
        , SA.textAnchor "middle"
        ]
        [ Svg.text label ]
    ]


superscript : Int -> String
superscript n =
    let
        digit d =
            case d of
                '0' ->
                    "⁰"

                '1' ->
                    "¹"

                '2' ->
                    "²"

                '3' ->
                    "³"

                '4' ->
                    "⁴"

                '5' ->
                    "⁵"

                '6' ->
                    "⁶"

                '7' ->
                    "⁷"

                '8' ->
                    "⁸"

                '9' ->
                    "⁹"

                '-' ->
                    "⁻"

                _ ->
                    ""
    in
    String.fromInt n
        |> String.toList
        |> List.map digit
        |> String.concat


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
    case Maybe.andThen (\h -> findBy h risks) model.hovered of
        Just r ->
            singleDetail r

        Nothing ->
            selectionDetail model risks


selectionDetail : Model -> List Risk -> Html Msg
selectionDetail model risks =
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
            singleDetail r

        many ->
            comparisonDetail many


singleDetail : Risk -> Html Msg
singleDetail r =
    div [ class "detail" ]
        [ h2 [] [ text r.name ]
        , p [ class "headline" ]
            [ span [ class "big" ] [ text (formatMicromorts r.micromorts) ]
            , text " µmt "
            , span [ class "muted" ] [ text (humanizeExposure r.exposure) ]
            ]
        , p []
            [ span [ class ("badge " ++ catClass r.category) ] [ text r.category ]
            , text " · "
            , text (humanizeExposure r.exposure)
            , case r.year of
                Just y ->
                    text (" · " ++ String.fromInt y)

                Nothing ->
                    text ""
            , case r.region of
                Just rg ->
                    text (" · " ++ rg)

                Nothing ->
                    text ""
            ]
        , maybeP "Detail: " r.exposureDetail
        , maybeP "Population: " r.population
        , maybeP "Original: " r.originalValue
        , maybeP "Notes: " r.notes
        , viewTags r.tags
        , viewSource r.source
        ]


comparisonDetail : List Risk -> Html Msg
comparisonDetail rs =
    div [ class "detail comparison" ]
        [ div [ class "comparison-head" ]
            [ h2 [] [ text (String.fromInt (List.length rs) ++ " selected") ]
            , button [ class "clear", onClick ClearSelection ] [ text "Clear" ]
            ]
        , ratioNote rs
        , div [ class "comparison-list" ] (List.map comparisonRow rs)
        ]


comparisonRow : Risk -> Html Msg
comparisonRow r =
    div [ class "comparison-row" ]
        [ span [ class ("badge " ++ catClass r.category) ] [ text r.category ]
        , span [ class "cmp-name" ] [ text r.name ]
        , span [ class "cmp-val" ] [ text (formatMicromorts r.micromorts ++ " µmt") ]
        , button
            [ class "cmp-remove"
            , A.title "Remove from selection"
            , onClick (Deselect r.slug)
            ]
            [ text "×" ]
        ]


ratioNote : List Risk -> Html Msg
ratioNote rs =
    let
        vals =
            List.map .micromorts rs
    in
    case ( List.maximum vals, List.minimum (List.filter (\v -> v > 0) vals) ) of
        ( Just hi, Just lo ) ->
            if hi > lo then
                p [ class "muted small" ]
                    [ text ("Top is " ++ formatMicromorts (hi / lo) ++ "× the bottom.") ]

            else
                text ""

        _ ->
            text ""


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
        toFixed 1 m

    else if m >= 1 then
        toFixed 2 m

    else if m >= 0.01 then
        toFixed 3 m

    else
        toFixed 5 m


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
